"""Questions en langage naturel sur les chiffres du dossier (lot 7D).

Déroulé : la personne pose une question (route HTTP) → une ligne « pending » est
enregistrée et auditée → le worker envoie à l'API Claude la question, la date du
jour, les exercices et le plan de comptes (numéros et libellés, **aucun montant**) ;
l'IA renvoie un plan (`kora.ai.questions`) que Kora contrôle, puis **Kora calcule**
l'indicateur par la balance (`reports.trial_balance`, écritures validées) et
enregistre les chiffres. Aucune requête SQL n'est construite à partir de la réponse
de l'IA : seuls un indicateur du catalogue, deux dates et un préfixe de chiffres en
sortent, chacun vérifié.

Garanties communes à 7B/7C : désactivée par défaut au serveur et par dossier,
plafonds de coût communs, aucune transaction ouverte pendant l'appel externe, jetons
enregistrés. Lecture seule : rien n'est écrit en comptabilité.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.accounting import reports
from kora.accounting.dashboard import TREASURY_PREFIXES
from kora.ai import claude, questions
from kora.ai.proposals import disabled, reserve
from kora.audit.service import record_event
from kora.core.config import get_settings
from kora.core.errors import BusinessRuleError, NotFoundError
from kora.models.accounting import Account
from kora.models.ai import AiQuestion, ProposalStatus
from kora.models.common import utcnow
from kora.models.identity import Company
from kora.models.organization import FiscalYear, FiscalYearStatus
from kora.tenancy.module_config import require_enabled_module
from kora.tenancy.modules import Module

logger = logging.getLogger(__name__)

Metric = questions.Metric

MAX_TOKENS = 1024
HISTORY = 20
DETAILS = 10
# Une question sans réponse au-delà de ce délai est présentée comme perdue
# (worker interrompu) : la personne la repose.
STALE_AFTER = timedelta(minutes=10)


def request(
    session: Session,
    *,
    company_id: uuid.UUID,
    user_id: uuid.UUID,
    ip_address: str | None,
    question: str,
) -> AiQuestion:
    settings = get_settings()
    if not settings.ai_claude_enabled:
        raise disabled()
    require_enabled_module(session, company_id, Module.AI)
    text = " ".join(question.split())
    if not text:
        raise BusinessRuleError("La question est vide.")
    if len(text) > questions.MAX_QUESTION:
        raise BusinessRuleError(f"La question dépasse {questions.MAX_QUESTION} caractères.")
    reserve(company_id, user_id)
    row = AiQuestion(
        tenant_id=company_id,
        question=text,
        status=ProposalStatus.PENDING,
        requested_by_user_id=user_id,
    )
    session.add(row)
    session.flush()
    record_event(
        session,
        action="ai_question.requested",
        entity_type="ai_question",
        entity_id=row.id,
        # Le texte reste dans la table du dossier ; l'audit n'en garde que la taille.
        payload={"longueur": len(text)},
        actor_user_id=user_id,
        ip_address=ip_address,
    )
    session.commit()
    return row


def history(session: Session, company_id: uuid.UUID, user_id: uuid.UUID) -> list[AiQuestion]:
    """Dernières questions de la personne dans ce dossier (les plus récentes d'abord)."""
    return list(
        session.execute(
            select(AiQuestion)
            .where(
                AiQuestion.tenant_id == company_id,
                AiQuestion.requested_by_user_id == user_id,
            )
            .order_by(AiQuestion.created_at.desc(), AiQuestion.id)
            .limit(HISTORY)
        ).scalars()
    )


def get(
    session: Session, company_id: uuid.UUID, user_id: uuid.UUID, question_id: uuid.UUID
) -> AiQuestion:
    row = session.execute(
        select(AiQuestion).where(
            AiQuestion.id == question_id,
            AiQuestion.tenant_id == company_id,
            AiQuestion.requested_by_user_id == user_id,
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Question introuvable.")
    return row


def is_stale(row: AiQuestion) -> bool:
    return row.status == ProposalStatus.PENDING and row.created_at < utcnow() - STALE_AFTER


# --- Calcul (déterministe, sans IA)


@dataclass
class Answer:
    metric: Metric
    date_from: date | None
    date_to: date
    fiscal_year_start: date
    fiscal_year_end: date
    account_prefix: str | None
    value: int
    currency: str
    debit: int | None = None
    credit: int | None = None
    details: list[tuple[str, str, int]] = field(default_factory=list)
    accounts_count: int = 0
    checks: list[str] = field(default_factory=list)

    def as_json(self, understood_as: str) -> dict[str, Any]:
        return {
            "metric": self.metric.value,
            "understood_as": understood_as,
            "date_from": self.date_from.isoformat() if self.date_from else None,
            "date_to": self.date_to.isoformat(),
            "fiscal_year_start": self.fiscal_year_start.isoformat(),
            "fiscal_year_end": self.fiscal_year_end.isoformat(),
            "account_prefix": self.account_prefix,
            "value": str(self.value),
            "debit": None if self.debit is None else str(self.debit),
            "credit": None if self.credit is None else str(self.credit),
            "currency": self.currency,
            "details": [
                {"number": number, "label": label, "amount": str(amount)}
                for number, label, amount in self.details
            ],
            "accounts_count": self.accounts_count,
            "checks": self.checks,
        }


def _covering_year(session: Session, company_id: uuid.UUID, on: date) -> FiscalYear | None:
    return session.execute(
        select(FiscalYear).where(
            FiscalYear.tenant_id == company_id,
            FiscalYear.start_date <= on,
            FiscalYear.end_date >= on,
        )
    ).scalar_one_or_none()


def _matches(number: str, prefixes: tuple[str, ...]) -> bool:
    return number.startswith(prefixes)


def compute(
    session: Session,
    company_id: uuid.UUID,
    plan: questions.CheckedPlan,
    *,
    today: date,
    currency: str,
) -> Answer:
    """Calcule l'indicateur du plan sur les écritures validées. Lève
    `questions.PlanRejected` (no_fiscal_year, period_reversed)."""
    end = plan.date_to or today
    fiscal_year = _covering_year(session, company_id, end)
    if fiscal_year is None:
        raise questions.PlanRejected("no_fiscal_year")
    checks: list[str] = []
    stock = plan.metric in questions.STOCK_METRICS
    start = fiscal_year.start_date if stock else (plan.date_from or fiscal_year.start_date)
    if start < fiscal_year.start_date:
        start = fiscal_year.start_date
        checks.append("periode_ramenee_a_l_exercice")
    if end < start:
        raise questions.PlanRejected("period_reversed")
    period = reports.Period(fiscal_year, start, end)
    rows = reports.trial_balance(session, company_id, period, reports.AccountFilter())

    metric = plan.metric
    flows: list[tuple[str, str, int]]
    debit: int | None = None
    credit: int | None = None
    if metric in questions.STOCK_METRICS:
        prefixes, sign = {
            Metric.TRESORERIE: (TREASURY_PREFIXES, 1),
            Metric.CREANCES_CLIENTS: (("41",), 1),
            Metric.DETTES_FOURNISSEURS: (("40",), -1),
            Metric.SOLDE_COMPTE: ((plan.account_prefix or "",), 1),
        }[metric]
        flows = [
            (r.number, r.label, sign * r.closing) for r in rows if _matches(r.number, prefixes)
        ]
    elif metric == Metric.MOUVEMENTS_COMPTE:
        selected = [r for r in rows if r.number.startswith(plan.account_prefix or "")]
        debit = sum(r.period_debit for r in selected)
        credit = sum(r.period_credit for r in selected)
        flows = [(r.number, r.label, r.period_debit - r.period_credit) for r in selected]
    else:
        prefixes, sign = {
            Metric.CHIFFRE_AFFAIRES: (("70",), -1),
            Metric.PRODUITS: (("7",), -1),
            Metric.CHARGES: (("6",), 1),
            Metric.RESULTAT: (("6", "7", "8"), -1),
        }[metric]
        flows = [
            (r.number, r.label, sign * (r.period_debit - r.period_credit))
            for r in rows
            if _matches(r.number, prefixes)
        ]
    if fiscal_year.status != FiscalYearStatus.CLOSED.value and metric in (
        Metric.RESULTAT,
        Metric.CHARGES,
        Metric.PRODUITS,
    ):
        checks.append("avant_inventaire")
    if end > today:
        checks.append("date_future")
    nonzero = [f for f in flows if f[2] != 0]
    nonzero.sort(key=lambda f: (-abs(f[2]), f[0]))
    return Answer(
        metric=metric,
        date_from=None if stock else start,
        date_to=end,
        fiscal_year_start=fiscal_year.start_date,
        fiscal_year_end=fiscal_year.end_date,
        account_prefix=plan.account_prefix,
        value=sum(f[2] for f in flows),
        currency=currency,
        debit=debit,
        credit=credit,
        details=nonzero[:DETAILS],
        accounts_count=len(nonzero),
        checks=checks,
    )


# --- Exécution par le worker


def _context(
    session: Session, company_id: uuid.UUID
) -> tuple[list[questions.FiscalYearOption], list[questions.AccountOption]]:
    years = [
        questions.FiscalYearOption(fy.start_date, fy.end_date, fy.status == "CLOSED")
        for fy in session.execute(
            select(FiscalYear)
            .where(FiscalYear.tenant_id == company_id)
            .order_by(FiscalYear.start_date.desc())
            .limit(5)
        ).scalars()
    ]
    accounts = [
        questions.AccountOption(number, label)
        for number, label in session.execute(
            select(Account.number, Account.label)
            .where(Account.tenant_id == company_id, Account.is_active.is_(True))
            .order_by(Account.number)
            .limit(questions.MAX_ACCOUNTS)
        ).all()
    ]
    return years, accounts


def _finish(
    session: Session,
    question_id: uuid.UUID,
    *,
    plan: dict[str, Any] | None = None,
    answer: dict[str, Any] | None = None,
    result: claude.Structured[questions.QuestionPlan] | None = None,
    error_code: str | None = None,
) -> None:
    row = session.execute(
        select(AiQuestion).where(AiQuestion.id == question_id).with_for_update()
    ).scalar_one_or_none()
    if row is None or row.status != ProposalStatus.PENDING:
        session.rollback()
        return
    row.completed_at = utcnow()
    row.plan = plan
    if result is not None:
        row.model = result.model
        row.input_tokens = result.input_tokens
        row.output_tokens = result.output_tokens
    if answer is None:
        row.status = ProposalStatus.FAILED
        row.error_code = error_code or "error"
    else:
        row.status = ProposalStatus.SUCCEEDED
        row.answer = answer
    session.commit()
    logger.info(
        "Question IA terminée",
        extra={"question": str(question_id), "statut": row.status, "code": row.error_code},
    )


def perform(session: Session, question_id: uuid.UUID) -> None:
    """Exécutée par le worker, la session étant liée au tenant de la question."""
    settings = get_settings()
    row = session.get(AiQuestion, question_id)
    if row is None or row.status != ProposalStatus.PENDING:
        session.rollback()
        return
    company_id, text = row.tenant_id, row.question
    if not settings.ai_claude_enabled or settings.anthropic_api_key is None:
        session.rollback()
        _finish(session, question_id, error_code="disabled")
        return
    company = session.get(Company, company_id)
    currency = company.currency if company is not None else ""
    years, accounts = _context(session, company_id)
    today = utcnow().date()
    session.rollback()  # rien n'est verrouillé pendant l'appel externe
    try:
        result = claude.structured(
            system=questions.SYSTEM,
            user=questions.user_prompt(text, today=today, fiscal_years=years, accounts=accounts),
            schema=questions.QuestionPlan,
            max_tokens=MAX_TOKENS,
        )
    except claude.ClaudeError as exc:
        _finish(session, question_id, error_code=exc.code)
        return
    plan_json = result.value.model_dump(mode="json")
    try:
        checked = questions.check_plan(result.value, accounts=accounts)
        answer = compute(session, company_id, checked, today=today, currency=currency)
    except questions.PlanRejected as exc:
        session.rollback()
        _finish(session, question_id, plan=plan_json, result=result, error_code=exc.code)
        return
    payload = answer.as_json(checked.understood_as)
    session.rollback()
    _finish(session, question_id, plan=plan_json, answer=payload, result=result)
