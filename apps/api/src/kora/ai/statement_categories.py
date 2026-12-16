"""Catégorisation en lot d'un relevé par l'IA générative (lot 7C).

Déroulé : la personne demande la catégorisation d'un relevé importé (route HTTP) →
une ligne « pending » est enregistrée et auditée → le worker envoie à l'API Claude
les lignes **en attente** (date, sens, montant, libellé, référence), la liste fermée
des comptes d'imputation du dossier et, par ligne, le compte déjà utilisé pour un
libellé proche (L5b) ; il contrôle la réponse (`categorizing`) et l'enregistre.

Garanties : mêmes que 7B (désactivée par défaut au serveur et par dossier, plafonds
de coût communs, aucune transaction ouverte pendant l'appel, jetons enregistrés) ;
**aucun mouvement ni écriture n'est créé ici** : l'application, ligne par ligne,
est un acte humain distinct (`kora.treasury.ai_apply`).
"""

from __future__ import annotations

import itertools
import logging
import uuid
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from kora.ai import categorizing, claude
from kora.ai.proposals import disabled, reserve
from kora.audit.service import record_event
from kora.core.config import get_settings
from kora.core.errors import ConflictError, NotFoundError
from kora.models.accounting import Account
from kora.models.ai import AiStatementCategorization, ProposalStatus
from kora.models.common import utcnow
from kora.models.identity import Company
from kora.models.treasury import BankStatement, BankStatementLine, StatementLineStatus
from kora.tenancy.module_config import require_enabled_module
from kora.tenancy.modules import Module
from kora.treasury import suggestions

logger = logging.getLogger(__name__)

# Réponse longue (une ligne par opération) : délai et volume propres au lot.
TIMEOUT_SECONDS = 300
MAX_TOKENS = 16_000
# Classes proposées comme contrepartie : capitaux et emprunts, tiers, charges, produits.
_CLASSES = ("1", "4", "6", "7")


@dataclass(frozen=True)
class Requested:
    categorization: AiStatementCategorization
    enqueue: bool


def _statement(session: Session, company_id: uuid.UUID, statement_id: uuid.UUID) -> BankStatement:
    statement = session.execute(
        select(BankStatement).where(
            BankStatement.id == statement_id, BankStatement.tenant_id == company_id
        )
    ).scalar_one_or_none()
    if statement is None:
        raise NotFoundError("Relevé introuvable.")
    return statement


def find(
    session: Session, company_id: uuid.UUID, statement_id: uuid.UUID
) -> AiStatementCategorization | None:
    return session.execute(
        select(AiStatementCategorization).where(
            AiStatementCategorization.tenant_id == company_id,
            AiStatementCategorization.statement_id == statement_id,
        )
    ).scalar_one_or_none()


def get(
    session: Session, company_id: uuid.UUID, statement_id: uuid.UUID
) -> AiStatementCategorization:
    _statement(session, company_id, statement_id)
    row = find(session, company_id, statement_id)
    if row is None:
        raise NotFoundError("Aucune catégorisation demandée pour ce relevé.")
    return row


def _pending_lines(
    session: Session, company_id: uuid.UUID, statement_id: uuid.UUID
) -> list[BankStatementLine]:
    return list(
        session.execute(
            select(BankStatementLine)
            .where(
                BankStatementLine.tenant_id == company_id,
                BankStatementLine.statement_id == statement_id,
                BankStatementLine.status == StatementLineStatus.PENDING.value,
            )
            .order_by(BankStatementLine.line_no)
            .limit(categorizing.MAX_LINES)
        ).scalars()
    )


def request(
    session: Session,
    *,
    company_id: uuid.UUID,
    user_id: uuid.UUID,
    ip_address: str | None,
    statement_id: uuid.UUID,
) -> Requested:
    settings = get_settings()
    if not settings.ai_claude_enabled:
        raise disabled()
    require_enabled_module(session, company_id, Module.AI)
    statement = _statement(session, company_id, statement_id)
    # Deux demandes simultanées pour un relevé : une seule passe (verrou de
    # transaction, sans droit de modification sur les relevés).
    session.execute(
        select(
            func.pg_advisory_xact_lock(
                func.hashtextextended(f"kora:ai-categorization:{statement_id}", 0)
            )
        )
    )
    row = find(session, company_id, statement_id)
    if row is not None and row.status == ProposalStatus.SUCCEEDED:
        session.commit()
        return Requested(row, enqueue=False)
    if row is not None and row.status == ProposalStatus.PENDING:
        stale = timedelta(seconds=3 * TIMEOUT_SECONDS + 60)
        blocked = row.updated_at < utcnow() - stale
        if blocked:
            row.updated_at = utcnow()
        session.commit()
        return Requested(row, enqueue=blocked)
    if not _pending_lines(session, company_id, statement_id):
        raise ConflictError("Aucune ligne en attente dans ce relevé.")
    reserve(company_id, user_id)
    if row is None:
        row = AiStatementCategorization(
            tenant_id=company_id,
            statement_id=statement_id,
            status=ProposalStatus.PENDING,
            requested_by_user_id=user_id,
        )
        session.add(row)
    else:  # échouée : relance de la même ligne
        row.status = ProposalStatus.PENDING
        row.error_code = None
        row.completed_at = None
        row.requested_by_user_id = user_id
    session.flush()
    record_event(
        session,
        action="ai_categorization.requested",
        entity_type="bank_statement",
        entity_id=statement.id,
        payload={"categorization_id": str(row.id), "releve": statement.filename},
        actor_user_id=user_id,
        ip_address=ip_address,
    )
    session.commit()
    return Requested(row, enqueue=True)


def _accounts(session: Session, company_id: uuid.UUID) -> list[categorizing.AccountOption]:
    """Comptes d'imputation actifs des classes proposées (aucun compte de regroupement)."""
    rows = list(
        session.execute(
            select(Account).where(Account.tenant_id == company_id).order_by(Account.number)
        ).scalars()
    )
    # Numéros triés : un compte a des sous-comptes si et seulement si son successeur
    # immédiat commence par son numéro.
    numbers = sorted(a.number for a in rows)
    parents = {
        number
        for number, following in itertools.pairwise(numbers)
        if following != number and following.startswith(number)
    }
    return [
        categorizing.AccountOption(str(a.id), a.number, a.label)
        for a in rows
        if a.is_active and a.number.startswith(_CLASSES) and a.number not in parents
    ]


def _inputs(
    session: Session, company_id: uuid.UUID, lines: list[BankStatementLine]
) -> list[categorizing.LineInput]:
    inputs = []
    for line in lines:
        kind = "DEPOT" if line.amount > 0 else "RETRAIT"
        found = suggestions.suggest_counterparts(session, company_id, line.label, kind)
        inputs.append(
            categorizing.LineInput(
                line_id=str(line.id),
                line_no=line.line_no,
                value_date=line.value_date,
                amount=line.amount,
                label=line.label,
                reference=line.reference,
                history_number=found[0].account_number if found else None,
            )
        )
    return inputs


def _finish(
    session: Session,
    row_id: uuid.UUID,
    *,
    result: claude.Structured[categorizing.StatementCategories] | None = None,
    proposals: dict[str, object] | None = None,
    lines_sent: int | None = None,
    error_code: str | None = None,
) -> None:
    row = session.execute(
        select(AiStatementCategorization)
        .where(AiStatementCategorization.id == row_id)
        .with_for_update()
    ).scalar_one_or_none()
    if row is None or row.status != ProposalStatus.PENDING:
        session.rollback()
        return
    row.completed_at = utcnow()
    row.lines_sent = lines_sent
    if result is None or proposals is None:
        row.status = ProposalStatus.FAILED
        row.error_code = error_code or "error"
    else:
        row.status = ProposalStatus.SUCCEEDED
        row.error_code = None
        row.proposals = proposals
        row.model = result.model
        row.input_tokens = result.input_tokens
        row.output_tokens = result.output_tokens
    session.commit()
    logger.info(
        "Catégorisation IA terminée",
        extra={"categorisation": str(row_id), "statut": row.status, "code": row.error_code},
    )


def perform(session: Session, row_id: uuid.UUID) -> None:
    """Exécutée par le worker, la session étant liée au tenant du relevé."""
    settings = get_settings()
    row = session.get(AiStatementCategorization, row_id)
    if row is None or row.status != ProposalStatus.PENDING:
        session.rollback()
        return
    company_id, statement_id = row.tenant_id, row.statement_id
    if not settings.ai_claude_enabled or settings.anthropic_api_key is None:
        session.rollback()
        _finish(session, row_id, error_code="disabled")
        return
    company = session.get(Company, company_id)
    currency = company.currency if company is not None else ""
    lines = _inputs(session, company_id, _pending_lines(session, company_id, statement_id))
    accounts = _accounts(session, company_id)
    session.rollback()  # rien n'est verrouillé pendant l'appel externe
    if not lines:
        _finish(session, row_id, lines_sent=0, error_code="no_pending_line")
        return
    if not accounts:
        _finish(session, row_id, lines_sent=0, error_code="no_account")
        return
    try:
        result = claude.structured(
            system=categorizing.SYSTEM,
            user=categorizing.user_prompt(lines, accounts, currency),
            schema=categorizing.StatementCategories,
            max_tokens=MAX_TOKENS,
            timeout_seconds=TIMEOUT_SECONDS,
        )
    except claude.ClaudeError as exc:
        _finish(session, row_id, lines_sent=len(lines), error_code=exc.code)
        return
    proposals = categorizing.build_proposals(result.value, lines=lines, accounts=accounts)
    _finish(session, row_id, result=result, proposals=dict(proposals), lines_sent=len(lines))
