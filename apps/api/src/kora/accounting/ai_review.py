"""Revue commentée du dossier (lot 7E).

Déroulé : la personne demande un commentaire de la revue automatique d'une période
(route HTTP) → Kora recalcule la revue L5a sous instantané, **fige les constats** (code
de règle, gravité, nombre) avec la période et les seuils, enregistre une ligne
« pending » et l'audite → le worker envoie ces seuls éléments à l'API Claude, contrôle
la réponse (`kora.ai.review_commentary` : règles connues, aucun chiffre) et l'enregistre.

L'IA ne voit ni écriture, ni libellé, ni tiers, ni montant. Garanties communes à
7B/7C/7D : désactivée par défaut au serveur et par dossier, plafonds de coût communs,
aucune transaction ouverte pendant l'appel externe, jetons enregistrés. Lecture seule :
rien n'est écrit en comptabilité.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.accounting import reports, review
from kora.ai import automation, claude, review_commentary
from kora.ai.proposals import disabled, reserve
from kora.audit.service import record_event
from kora.core.config import get_settings
from kora.core.errors import BusinessRuleError, KoraError
from kora.db.snapshot import lecture_instantanee
from kora.models.ai import AiReviewCommentary, ProposalStatus
from kora.models.common import utcnow
from kora.models.organization import FiscalYear, FiscalYearStatus
from kora.tenancy.module_config import require_enabled_module
from kora.tenancy.modules import Module

logger = logging.getLogger(__name__)

MAX_TOKENS = 2048
# Un commentaire sans réponse au-delà de ce délai est présenté comme perdu (worker
# interrompu) : une nouvelle demande est alors acceptée.
STALE_AFTER = timedelta(minutes=10)


@dataclass(frozen=True)
class Requested:
    commentary: AiReviewCommentary
    enqueue: bool


def is_stale(row: AiReviewCommentary) -> bool:
    return row.status == ProposalStatus.PENDING and row.created_at < utcnow() - STALE_AFTER


def context(company_id: uuid.UUID, period: reports.Period) -> review_commentary.ReviewContext:
    """Constats de la revue L5a, lus sous instantané (KF-05), réduits à ce que l'IA peut
    recevoir."""
    with lecture_instantanee(company_id) as snap:
        findings = review.review(snap, company_id, period)
    return review_commentary.ReviewContext(
        date_from=period.date_from,
        date_to=period.date_to,
        fiscal_year_closed=period.fiscal_year.status == FiscalYearStatus.CLOSED.value,
        draft_age_days=review.DRAFT_AGE_DAYS,
        outlier_factor=review.OUTLIER_FACTOR,
        findings=[
            review_commentary.FindingSummary(f.rule.value, f.severity.value, f.count)
            for f in findings
        ],
    )


def _latest(
    session: Session, company_id: uuid.UUID, period: reports.Period
) -> AiReviewCommentary | None:
    return session.execute(
        select(AiReviewCommentary)
        .where(
            AiReviewCommentary.tenant_id == company_id,
            AiReviewCommentary.fiscal_year_id == period.fiscal_year.id,
            AiReviewCommentary.date_from == period.date_from,
            AiReviewCommentary.date_to == period.date_to,
        )
        .order_by(AiReviewCommentary.created_at.desc(), AiReviewCommentary.id)
        .limit(1)
    ).scalar_one_or_none()


def latest(
    session: Session,
    company_id: uuid.UUID,
    fiscal_year_id: uuid.UUID,
    date_from: date | None,
    date_to: date | None,
) -> AiReviewCommentary | None:
    """Dernier commentaire demandé pour cette période exacte, s'il y en a un."""
    period = reports.resolve_period(session, company_id, fiscal_year_id, date_from, date_to)
    return _latest(session, company_id, period)


def request(
    session: Session,
    *,
    company_id: uuid.UUID,
    user_id: uuid.UUID,
    ip_address: str | None,
    fiscal_year_id: uuid.UUID,
    date_from: date | None,
    date_to: date | None,
) -> Requested:
    settings = get_settings()
    if not settings.ai_claude_enabled:
        raise disabled()
    require_enabled_module(session, company_id, Module.AI)
    period = reports.resolve_period(session, company_id, fiscal_year_id, date_from, date_to)
    current = _latest(session, company_id, period)
    if current is not None and current.status == ProposalStatus.PENDING and not is_stale(current):
        # Une demande en cours suffit : pas de second appel facturé.
        session.commit()
        return Requested(current, enqueue=False)
    snapshot = context(company_id, period)
    if not snapshot.findings:
        raise BusinessRuleError("Aucun point à vérifier sur cette période : rien à commenter.")
    reserve(company_id, user_id)
    row = AiReviewCommentary(
        tenant_id=company_id,
        fiscal_year_id=period.fiscal_year.id,
        date_from=period.date_from,
        date_to=period.date_to,
        status=ProposalStatus.PENDING,
        review=snapshot.as_json(),
        requested_by_user_id=user_id,
    )
    session.add(row)
    session.flush()
    record_event(
        session,
        action="ai_review_commentary.requested",
        entity_type="ai_review_commentary",
        entity_id=row.id,
        payload={
            "fiscal_year_id": str(period.fiscal_year.id),
            "date_from": period.date_from.isoformat(),
            "date_to": period.date_to.isoformat(),
            "constats": [f.rule for f in snapshot.findings],
        },
        actor_user_id=user_id,
        ip_address=ip_address,
    )
    session.commit()
    return Requested(row, enqueue=True)


# --- Exécution par le worker


def _finish(
    session: Session,
    commentary_id: uuid.UUID,
    *,
    commentary: dict[str, Any] | None = None,
    result: claude.Structured[review_commentary.ReviewCommentary] | None = None,
    error_code: str | None = None,
) -> None:
    row = session.execute(
        select(AiReviewCommentary).where(AiReviewCommentary.id == commentary_id).with_for_update()
    ).scalar_one_or_none()
    if row is None or row.status != ProposalStatus.PENDING:
        session.rollback()
        return
    row.completed_at = utcnow()
    if result is not None:
        row.model = result.model
        row.input_tokens = result.input_tokens
        row.output_tokens = result.output_tokens
    if commentary is None:
        row.status = ProposalStatus.FAILED
        row.error_code = error_code or "error"
    else:
        row.status = ProposalStatus.SUCCEEDED
        row.commentary = commentary
    session.commit()
    logger.info(
        "Revue commentée IA terminée",
        extra={"commentaire": str(commentary_id), "statut": row.status, "code": row.error_code},
    )


def perform(session: Session, commentary_id: uuid.UUID) -> None:
    """Exécutée par le worker, la session étant liée au tenant du commentaire."""
    settings = get_settings()
    row = session.get(AiReviewCommentary, commentary_id)
    if row is None or row.status != ProposalStatus.PENDING:
        session.rollback()
        return
    snapshot = review_commentary.ReviewContext.of(row.review)
    session.rollback()  # rien n'est verrouillé pendant l'appel externe
    if not settings.ai_claude_enabled or settings.anthropic_api_key is None:
        _finish(session, commentary_id, error_code="disabled")
        return
    try:
        result = claude.structured(
            system=review_commentary.SYSTEM,
            user=review_commentary.user_prompt(snapshot),
            schema=review_commentary.ReviewCommentary,
            max_tokens=MAX_TOKENS,
        )
    except claude.ClaudeError as exc:
        _finish(session, commentary_id, error_code=exc.code)
        return
    try:
        checked = review_commentary.check_commentary(
            result.value, rules=[f.rule for f in snapshot.findings]
        )
    except review_commentary.CommentaryRejected as exc:
        _finish(session, commentary_id, result=result, error_code=exc.code)
        return
    _finish(session, commentary_id, commentary=checked, result=result)


# --- Revue commentée hebdomadaire (7F2)


def weekly(session: Session, company_id: uuid.UUID, today: date) -> bool:
    """Chaque lundi, si le dossier l'a voulu : revue commentée de l'exercice en cours,
    du début de l'exercice à aujourd'hui, demandée au nom de la personne qui a activé
    l'automatisme (mêmes contrôles et plafonds qu'un clic). Renvoie vrai si une demande
    a été mise en file. Une période sans constat n'appelle pas l'IA."""
    from kora.worker import tasks  # noqa: PLC0415  (cycle d'import)
    from kora.worker.enqueue import enqueue  # noqa: PLC0415

    if today.weekday() != 0:
        return False
    user_id = automation.claim_scheduled(session, company_id, "weekly_review", today)
    if user_id is None:
        return False
    fiscal_year = session.execute(
        select(FiscalYear).where(
            FiscalYear.tenant_id == company_id,
            FiscalYear.start_date <= today,
            FiscalYear.end_date >= today,
        )
    ).scalar_one_or_none()
    if fiscal_year is None:
        session.rollback()
        return False
    try:
        requested = request(
            session,
            company_id=company_id,
            user_id=user_id,
            ip_address=None,
            fiscal_year_id=fiscal_year.id,
            date_from=None,
            date_to=today,
        )
        if requested.enqueue:
            automation.trace(
                session,
                company_id=company_id,
                user_id=user_id,
                trigger="weekly_review",
                step="revue_commentee",
                target=requested.commentary.id,
            )
            enqueue(tasks.comment_review, str(company_id), str(requested.commentary.id))
    except KoraError as exc:
        automation.skipped(session, "weekly_review", company_id, exc)
        return False
    return requested.enqueue
