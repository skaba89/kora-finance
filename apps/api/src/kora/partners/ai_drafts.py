"""Fiche tiers depuis un texte collé (lot 7I) : demandes, exécution par le worker et
signalement des doublons possibles.

Mêmes garanties que 7G et 7H : module « Assistant IA » activé et moteur prêt, quotas
partagés des propositions IA, appel externe hors de toute transaction, audit sans le
texte (longueur seulement), historique propre à chaque personne. L'IA ne voit que le
texte collé : aucune donnée du dossier, pas même la liste des tiers.

Le résultat ne fait que pré-remplir le formulaire « Nouveau tier » : la fiche n'est
créée que par `partners.service.create_partner`, sur un clic de la personne.
"""

from __future__ import annotations

import logging
import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.ai import claude, partner_drafting, provider
from kora.ai.guided_drafting import DraftRejected
from kora.ai.proposals import disabled, reserve
from kora.audit.service import record_event
from kora.core.config import get_settings
from kora.core.errors import BusinessRuleError, NotFoundError
from kora.models.ai import AiPartnerDraft, ProposalStatus
from kora.models.common import utcnow
from kora.models.identity import Company
from kora.models.partners import Partner
from kora.tenancy.module_config import require_enabled_module
from kora.tenancy.modules import Module

logger = logging.getLogger(__name__)

MAX_TOKENS = 1024
HISTORY = 20
MAX_DUPLICATES = 5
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
) -> AiPartnerDraft:
    settings = get_settings()
    if not provider.enabled(settings):
        raise disabled()
    require_enabled_module(session, company_id, Module.AI)
    cleaned = " ".join(text.split())
    if not cleaned:
        raise BusinessRuleError("Le texte est vide.")
    if len(cleaned) > partner_drafting.MAX_TEXT:
        raise BusinessRuleError(f"Le texte dépasse {partner_drafting.MAX_TEXT} caractères.")
    reserve(company_id, user_id)
    row = AiPartnerDraft(
        tenant_id=company_id,
        text=cleaned,
        status=ProposalStatus.PENDING,
        requested_by_user_id=user_id,
    )
    session.add(row)
    session.flush()
    record_event(
        session,
        action="ai_partner_draft.requested",
        entity_type="ai_partner_draft",
        entity_id=row.id,
        # Le texte reste dans la table du dossier ; l'audit n'en garde que la taille.
        payload={"longueur": len(cleaned)},
        actor_user_id=user_id,
        ip_address=ip_address,
    )
    session.commit()
    return row


def history(session: Session, company_id: uuid.UUID, user_id: uuid.UUID) -> list[AiPartnerDraft]:
    """Dernières demandes de la personne dans ce dossier (les plus récentes d'abord)."""
    return list(
        session.execute(
            select(AiPartnerDraft)
            .where(
                AiPartnerDraft.tenant_id == company_id,
                AiPartnerDraft.requested_by_user_id == user_id,
            )
            .order_by(AiPartnerDraft.created_at.desc(), AiPartnerDraft.id)
            .limit(HISTORY)
        ).scalars()
    )


def get(
    session: Session, company_id: uuid.UUID, user_id: uuid.UUID, draft_id: uuid.UUID
) -> AiPartnerDraft:
    row = session.execute(
        select(AiPartnerDraft).where(
            AiPartnerDraft.id == draft_id,
            AiPartnerDraft.tenant_id == company_id,
            AiPartnerDraft.requested_by_user_id == user_id,
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Demande introuvable.")
    return row


def is_stale(row: AiPartnerDraft) -> bool:
    return row.status == ProposalStatus.PENDING and row.created_at < utcnow() - STALE_AFTER


# --- Exécution par le worker


def duplicates(
    session: Session, company_id: uuid.UUID, result: dict[str, Any]
) -> list[dict[str, str]]:
    """Tiers actifs du dossier qui ont le même nom (sans casse ni accents), le même
    e-mail ou le même téléphone (8 derniers chiffres) que la fiche proposée. Simple
    signalement : la personne décide."""
    name = partner_drafting.name_key(result.get("name"))
    email = (result.get("email") or "").casefold()
    phone = partner_drafting.phone_key(result.get("phone"))
    if not (name or email or phone):
        return []
    rows = session.execute(
        select(Partner.id, Partner.name, Partner.email, Partner.phone)
        .where(Partner.tenant_id == company_id, Partner.is_active.is_(True))
        .order_by(Partner.name, Partner.id)
    ).all()
    found = []
    for pid, pname, pemail, pphone in rows:
        same = (
            (name and partner_drafting.name_key(pname) == name)
            or (email and (pemail or "").casefold() == email)
            or (phone and partner_drafting.phone_key(pphone) == phone)
        )
        if same:
            found.append({"id": str(pid), "name": pname})
        if len(found) == MAX_DUPLICATES:
            break
    return found


def _finish(
    session: Session,
    draft_id: uuid.UUID,
    *,
    result: dict[str, Any] | None = None,
    structured: claude.Structured[partner_drafting.PartnerDraft] | None = None,
    error_code: str | None = None,
) -> None:
    row = session.execute(
        select(AiPartnerDraft).where(AiPartnerDraft.id == draft_id).with_for_update()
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
        found = duplicates(session, row.tenant_id, result)
        if found:
            checks = [*result["checks"], "doublon_possible"]
            result = {**result, "duplicates": found, "checks": checks}
        row.status = ProposalStatus.SUCCEEDED
        row.result = result
    session.commit()
    logger.info(
        "Fiche tiers depuis un texte terminée",
        extra={"demande": str(draft_id), "statut": row.status, "code": row.error_code},
    )


def perform(session: Session, draft_id: uuid.UUID) -> None:
    """Exécutée par le worker, la session étant liée au tenant de la demande."""
    settings = get_settings()
    row = session.get(AiPartnerDraft, draft_id)
    if row is None or row.status != ProposalStatus.PENDING:
        session.rollback()
        return
    text = row.text
    company = session.get(Company, row.tenant_id)
    own_names = [company.legal_name, company.trade_name or ""] if company is not None else []
    if not provider.ready(settings):
        session.rollback()
        _finish(session, draft_id, error_code="disabled")
        return
    session.rollback()  # rien n'est verrouillé pendant l'appel externe
    try:
        structured = provider.structured(
            system=partner_drafting.SYSTEM,
            user=partner_drafting.user_prompt(text),
            schema=partner_drafting.PartnerDraft,
            max_tokens=MAX_TOKENS,
        )
    except claude.ClaudeError as exc:
        _finish(session, draft_id, error_code=exc.code)
        return
    try:
        result = partner_drafting.check(structured.value, text=text)
        result = partner_drafting.drop_own_company(result, own_names)
    except DraftRejected as exc:
        _finish(session, draft_id, structured=structured, error_code=exc.code)
        return
    _finish(session, draft_id, result=result, structured=structured)
