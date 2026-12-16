"""Proposition d'écriture par l'IA à partir de la lecture d'une pièce (lot 7B).

Déroulé : la pièce a été lue (7A, texte reconnu par la passerelle DSIG) → la personne
demande une proposition (route HTTP) → une ligne « pending » est enregistrée et
auditée → le worker envoie **le seul texte reconnu** à l'API Claude, contrôle la
réponse (`drafting`) et enregistre la proposition (ou l'échec, avec un code).

Garanties :
- désactivée par défaut à deux niveaux : réglage serveur `KORA_AI_CLAUDE_ENABLED` et
  module « Assistant IA » du dossier ; aucun appel externe sinon ;
- plafonds de coût : demandes par dossier et par jour, par utilisateur et par heure
  (Redis, échec fermé) ; seule une demande qui part vers l'IA est comptée ;
- aucune transaction ouverte pendant l'appel ; jetons consommés enregistrés ;
- **aucune écriture comptable n'est créée ni modifiée ici** : l'application de la
  proposition est un acte humain distinct (`kora.accounting.ai_apply`).
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.ai import claude, drafting
from kora.audit.service import record_event
from kora.core import quota
from kora.core.config import get_settings
from kora.core.errors import (
    ConflictError,
    NotFoundError,
    ServiceUnavailableError,
    TooManyRequestsError,
)
from kora.models.ai import AiProposal, AttachmentReading, ProposalStatus, ReadingStatus
from kora.models.attachments import Attachment
from kora.models.common import utcnow
from kora.models.identity import Company
from kora.tenancy.module_config import require_enabled_module
from kora.tenancy.modules import Module

logger = logging.getLogger(__name__)

# Décimales des devises de dossier (ISO 4217) ; une autre devise est refusée.
_DECIMALS = {"GNF": 0, "XOF": 0, "XAF": 0, "EUR": 2, "USD": 2}


@dataclass(frozen=True)
class Requested:
    proposal: AiProposal
    enqueue: bool


def disabled() -> ServiceUnavailableError:
    return ServiceUnavailableError("L'assistant IA génératif n'est pas activé sur ce service.")


def _attachment(
    session: Session, company_id: uuid.UUID, attachment_id: uuid.UUID, *, lock: bool = False
) -> Attachment:
    query = select(Attachment).where(
        Attachment.id == attachment_id, Attachment.tenant_id == company_id
    )
    attachment = session.execute(query.with_for_update() if lock else query).scalar_one_or_none()
    if attachment is None:
        raise NotFoundError("Pièce introuvable.")
    return attachment


def find(session: Session, company_id: uuid.UUID, attachment_id: uuid.UUID) -> AiProposal | None:
    return session.execute(
        select(AiProposal).where(
            AiProposal.tenant_id == company_id, AiProposal.attachment_id == attachment_id
        )
    ).scalar_one_or_none()


def get(session: Session, company_id: uuid.UUID, attachment_id: uuid.UUID) -> AiProposal:
    _attachment(session, company_id, attachment_id)
    proposal = find(session, company_id, attachment_id)
    if proposal is None:
        raise NotFoundError("Aucune proposition demandée pour cette pièce.")
    return proposal


def _reserve(company_id: uuid.UUID, user_id: uuid.UUID) -> None:
    settings = get_settings()
    per_company = settings.ai_claude_requests_per_company_day
    per_user = settings.ai_claude_requests_per_user_hour
    if not quota.allowed(
        "ai-claude-company", str(company_id), limit=per_company, window_seconds=quota.DAY
    ):
        raise TooManyRequestsError(
            f"Limite de {per_company} propositions IA par jour atteinte pour ce dossier.",
            headers={"Retry-After": quota.retry_after(quota.DAY)},
        )
    if not quota.allowed("ai-claude-user", str(user_id), limit=per_user, window_seconds=quota.HOUR):
        raise TooManyRequestsError(
            f"Limite de {per_user} propositions IA par heure atteinte pour votre compte.",
            headers={"Retry-After": quota.retry_after(quota.HOUR)},
        )


def request(
    session: Session,
    *,
    company_id: uuid.UUID,
    user_id: uuid.UUID,
    ip_address: str | None,
    attachment_id: uuid.UUID,
) -> Requested:
    settings = get_settings()
    if not settings.ai_claude_enabled:
        raise disabled()
    require_enabled_module(session, company_id, Module.AI)
    # Verrou de la pièce : deux demandes simultanées ne créent qu'une proposition.
    attachment = _attachment(session, company_id, attachment_id, lock=True)
    reading = session.execute(
        select(AttachmentReading).where(
            AttachmentReading.tenant_id == company_id,
            AttachmentReading.attachment_id == attachment_id,
        )
    ).scalar_one_or_none()
    if reading is None or reading.status != ReadingStatus.SUCCEEDED or not reading.text:
        raise ConflictError("Lisez d'abord la pièce : la proposition part du texte reconnu.")
    proposal = find(session, company_id, attachment_id)
    if proposal is not None and proposal.status == ProposalStatus.SUCCEEDED:
        session.commit()
        return Requested(proposal, enqueue=False)
    if proposal is not None and proposal.status == ProposalStatus.PENDING:
        # SDK : jusqu'à trois tentatives du délai configuré, plus une marge.
        stale = timedelta(seconds=3 * settings.ai_claude_timeout_seconds + 60)
        blocked = proposal.updated_at < utcnow() - stale
        if blocked:
            proposal.updated_at = utcnow()
        session.commit()
        return Requested(proposal, enqueue=blocked)
    _reserve(company_id, user_id)
    if proposal is None:
        proposal = AiProposal(
            tenant_id=company_id,
            attachment_id=attachment_id,
            status=ProposalStatus.PENDING,
            requested_by_user_id=user_id,
        )
        session.add(proposal)
    else:  # échouée : relance de la même ligne
        proposal.status = ProposalStatus.PENDING
        proposal.error_code = None
        proposal.completed_at = None
        proposal.requested_by_user_id = user_id
    session.flush()
    record_event(
        session,
        action="ai_proposal.requested",
        entity_type="attachment",
        entity_id=attachment.id,
        payload={"proposal_id": str(proposal.id), "entry_id": str(attachment.entry_id)},
        actor_user_id=user_id,
        ip_address=ip_address,
    )
    session.commit()
    return Requested(proposal, enqueue=True)


def _finish(
    session: Session,
    proposal_id: uuid.UUID,
    *,
    result: claude.Structured[drafting.PieceExtraction] | None = None,
    proposal: dict[str, object] | None = None,
    error_code: str | None = None,
) -> None:
    row = session.execute(
        select(AiProposal).where(AiProposal.id == proposal_id).with_for_update()
    ).scalar_one_or_none()
    if row is None or row.status != ProposalStatus.PENDING:
        session.rollback()
        return
    row.completed_at = utcnow()
    if result is None or proposal is None:
        row.status = ProposalStatus.FAILED
        row.error_code = error_code or "error"
    else:
        row.status = ProposalStatus.SUCCEEDED
        row.error_code = None
        row.proposal = proposal
        row.model = result.model
        row.input_tokens = result.input_tokens
        row.output_tokens = result.output_tokens
    session.commit()
    logger.info(
        "Proposition IA terminée",
        extra={"proposition": str(proposal_id), "statut": row.status, "code": row.error_code},
    )


def perform(session: Session, proposal_id: uuid.UUID, natures: list[drafting.NatureOption]) -> None:
    """Exécutée par le worker, la session étant liée au tenant de la proposition.
    `natures` : natures de dépense de la saisie guidée (fournies par le worker, ce
    paquet n'important rien de la comptabilité)."""
    settings = get_settings()
    row = session.get(AiProposal, proposal_id)
    if row is None or row.status != ProposalStatus.PENDING:
        session.rollback()
        return
    company_id, attachment_id = row.tenant_id, row.attachment_id
    if not settings.ai_claude_enabled or settings.anthropic_api_key is None:
        session.rollback()
        _finish(session, proposal_id, error_code="disabled")
        return
    company = session.get(Company, company_id)
    reading = session.execute(
        select(AttachmentReading).where(
            AttachmentReading.tenant_id == company_id,
            AttachmentReading.attachment_id == attachment_id,
        )
    ).scalar_one_or_none()
    text = reading.text if reading is not None else None
    currency = company.currency if company is not None else ""
    session.rollback()  # rien n'est verrouillé pendant l'appel externe
    if not text:
        _finish(session, proposal_id, error_code="no_text")
        return
    if currency not in _DECIMALS:
        _finish(session, proposal_id, error_code="unsupported_currency")
        return
    try:
        result = claude.structured(
            system=drafting.SYSTEM,
            user=drafting.user_prompt(text, natures, currency),
            schema=drafting.PieceExtraction,
        )
    except claude.ClaudeError as exc:
        _finish(session, proposal_id, error_code=exc.code)
        return
    proposal = drafting.build_proposal(
        result.value, text=text, natures=natures, decimals=_DECIMALS[currency]
    )
    _finish(session, proposal_id, result=result, proposal=proposal)
