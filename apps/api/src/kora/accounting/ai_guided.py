"""Saisie en langage naturel (lot 7G).

Déroulé : la personne décrit une opération en une phrase (route HTTP) → une ligne
« pending » est enregistrée et auditée → le worker envoie au moteur IA la phrase, la
liste des 7 opérations et des listes fermées et numérotées (natures de la saisie guidée,
comptes de trésorerie, comptes de tiers : numéros et libellés, **aucun montant ni
solde**) ; l'IA renvoie des paramètres (`kora.ai.guided_drafting`) que Kora contrôle et
enregistre. Ces paramètres ne font que pré-remplir le formulaire de la saisie guidée :
la personne vérifie, puis l'aperçu et le brouillon idempotent existants
(`accounting/guided.py`) construisent l'écriture. Rien n'est écrit en comptabilité ici.

Garanties communes à 7B–7F : désactivée par défaut au serveur et par dossier, plafonds
de coût communs, aucune transaction ouverte pendant l'appel externe, jetons
enregistrés, codes d'erreur stables.
"""

from __future__ import annotations

import logging
import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.accounting import guided
from kora.ai import claude, guided_drafting, provider
from kora.ai.proposals import disabled, reserve
from kora.audit.service import record_event
from kora.core.config import get_settings
from kora.core.errors import BusinessRuleError, NotFoundError
from kora.exports.document import currency_decimals
from kora.models.ai import AiGuidedDraft, ProposalStatus
from kora.models.common import utcnow
from kora.models.identity import Company
from kora.tenancy.module_config import require_enabled_module
from kora.tenancy.modules import Module

logger = logging.getLogger(__name__)

MAX_TOKENS = 1024
HISTORY = 20
# Une demande sans réponse au-delà de ce délai est présentée comme perdue (worker
# interrompu) : la personne la renvoie.
STALE_AFTER = timedelta(minutes=10)


def request(
    session: Session,
    *,
    company_id: uuid.UUID,
    user_id: uuid.UUID,
    ip_address: str | None,
    text: str,
) -> AiGuidedDraft:
    settings = get_settings()
    if not provider.enabled(settings):
        raise disabled()
    require_enabled_module(session, company_id, Module.AI)
    cleaned = " ".join(text.split())
    if not cleaned:
        raise BusinessRuleError("La phrase est vide.")
    if len(cleaned) > guided_drafting.MAX_TEXT:
        raise BusinessRuleError(f"La phrase dépasse {guided_drafting.MAX_TEXT} caractères.")
    reserve(company_id, user_id)
    row = AiGuidedDraft(
        tenant_id=company_id,
        text=cleaned,
        status=ProposalStatus.PENDING,
        requested_by_user_id=user_id,
    )
    session.add(row)
    session.flush()
    record_event(
        session,
        action="ai_guided_draft.requested",
        entity_type="ai_guided_draft",
        entity_id=row.id,
        # La phrase reste dans la table du dossier ; l'audit n'en garde que la taille.
        payload={"longueur": len(cleaned)},
        actor_user_id=user_id,
        ip_address=ip_address,
    )
    session.commit()
    return row


def history(session: Session, company_id: uuid.UUID, user_id: uuid.UUID) -> list[AiGuidedDraft]:
    """Dernières demandes de la personne dans ce dossier (les plus récentes d'abord)."""
    return list(
        session.execute(
            select(AiGuidedDraft)
            .where(
                AiGuidedDraft.tenant_id == company_id,
                AiGuidedDraft.requested_by_user_id == user_id,
            )
            .order_by(AiGuidedDraft.created_at.desc(), AiGuidedDraft.id)
            .limit(HISTORY)
        ).scalars()
    )


def get(
    session: Session, company_id: uuid.UUID, user_id: uuid.UUID, draft_id: uuid.UUID
) -> AiGuidedDraft:
    row = session.execute(
        select(AiGuidedDraft).where(
            AiGuidedDraft.id == draft_id,
            AiGuidedDraft.tenant_id == company_id,
            AiGuidedDraft.requested_by_user_id == user_id,
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Demande introuvable.")
    return row


def is_stale(row: AiGuidedDraft) -> bool:
    return row.status == ProposalStatus.PENDING and row.created_at < utcnow() - STALE_AFTER


# --- Exécution par le worker


def lists(session: Session, company_id: uuid.UUID) -> guided_drafting.Lists:
    """Listes fermées proposées à l'IA : exactement les choix du formulaire guidé."""
    natures = [
        guided_drafting.Option(
            id=c.account.id,
            number=c.account.number,
            label=c.nature.label,
            sense=sense.value,
            vat_possible=c.nature.vat_possible,
        )
        for sense in guided.Sense
        for c in guided.nature_choices(session, company_id, sense)
    ]
    treasury = [
        guided_drafting.Option(id=a.id, number=a.number, label=a.label)
        for a in guided.treasury_accounts(session, company_id)
    ]
    parties = [
        guided_drafting.Option(id=a.id, number=a.number, label=a.label, sense=party.value)
        for party in guided.Party
        for a in guided.party_accounts(session, company_id, party)
    ]
    return guided_drafting.Lists.bounded(natures, treasury, parties)


def _finish(
    session: Session,
    draft_id: uuid.UUID,
    *,
    result: dict[str, Any] | None = None,
    structured: claude.Structured[guided_drafting.GuidedDraft] | None = None,
    error_code: str | None = None,
) -> None:
    row = session.execute(
        select(AiGuidedDraft).where(AiGuidedDraft.id == draft_id).with_for_update()
    ).scalar_one_or_none()
    if row is None or row.status != ProposalStatus.PENDING:
        session.rollback()
        return
    row.completed_at = utcnow()
    if structured is not None:
        row.model = structured.model
        row.input_tokens = structured.input_tokens
        row.output_tokens = structured.output_tokens
    if result is None:
        row.status = ProposalStatus.FAILED
        row.error_code = error_code or "error"
    else:
        row.status = ProposalStatus.SUCCEEDED
        row.result = result
    session.commit()
    logger.info(
        "Saisie en langage naturel terminée",
        extra={"demande": str(draft_id), "statut": row.status, "code": row.error_code},
    )


def perform(session: Session, draft_id: uuid.UUID) -> None:
    """Exécutée par le worker, la session étant liée au tenant de la demande."""
    settings = get_settings()
    row = session.get(AiGuidedDraft, draft_id)
    if row is None or row.status != ProposalStatus.PENDING:
        session.rollback()
        return
    company_id, text = row.tenant_id, row.text
    if not provider.ready(settings):
        session.rollback()
        _finish(session, draft_id, error_code="disabled")
        return
    company = session.get(Company, company_id)
    try:
        decimals = currency_decimals(company.currency if company is not None else "")
    except BusinessRuleError:
        session.rollback()
        _finish(session, draft_id, error_code="unsupported_currency")
        return
    choices = lists(session, company_id)
    session.rollback()  # rien n'est verrouillé pendant l'appel externe
    try:
        structured = provider.structured(
            system=guided_drafting.SYSTEM,
            user=guided_drafting.user_prompt(text, lists=choices),
            schema=guided_drafting.GuidedDraft,
            max_tokens=MAX_TOKENS,
        )
    except claude.ClaudeError as exc:
        _finish(session, draft_id, error_code=exc.code)
        return
    try:
        result = guided_drafting.check(
            structured.value, text=text, lists=choices, decimals=decimals
        )
    except guided_drafting.DraftRejected as exc:
        _finish(session, draft_id, structured=structured, error_code=exc.code)
        return
    _finish(session, draft_id, result=result, structured=structured)
