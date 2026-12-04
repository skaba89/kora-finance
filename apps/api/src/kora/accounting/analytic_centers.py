"""Gestion interne du référentiel, sans modifier les écritures comptables."""

import uuid

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from kora.audit.service import record_event
from kora.core.errors import BusinessRuleError, ConflictError, ForbiddenError, NotFoundError
from kora.db.tenant import bind_tenant
from kora.models.analytics import AnalyticCenter
from kora.models.identity import User
from kora.tenancy.access import resolve_role
from kora.tenancy.permissions import Permission, permissions_for


def create_center(
    session: Session, user: User, company_id: uuid.UUID, *, code: str, label: str
) -> uuid.UUID:
    """Création et audit dans la transaction de l'appelant."""
    role = resolve_role(session, user, company_id)
    if role is None:
        raise NotFoundError("Dossier introuvable.")
    if not user.is_active or Permission.ENTRIES_WRITE not in permissions_for(role):
        raise ForbiddenError("Votre rôle ne permet pas cette action.")
    bind_tenant(session, company_id)
    code, label = code.strip(), label.strip()
    if not 1 <= len(code) <= 64 or not 1 <= len(label) <= 200:
        raise BusinessRuleError("Code ou désignation invalide.")
    if "\x00" in code or "\x00" in label:
        raise BusinessRuleError("Code ou désignation invalide.")
    center_id = session.scalar(
        insert(AnalyticCenter)
        .values(tenant_id=company_id, code=code, label=label)
        .on_conflict_do_nothing(index_elements=["tenant_id", "code"])
        .returning(AnalyticCenter.id)
    )
    if center_id is None:
        raise ConflictError("Code analytique déjà utilisé.")
    if not isinstance(center_id, uuid.UUID):
        raise RuntimeError("Identifiant analytique invalide.")
    record_event(
        session,
        action="analytic_center.created",
        entity_type="analytic_center",
        entity_id=center_id,
        actor_user_id=user.id,
        payload={"code": code, "label": label},
    )
    return center_id
