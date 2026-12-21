"""Catalogue des axes analytiques (identité), sans ventilation ni double comptage."""

import uuid

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from kora.accounting.axis_identity import normalize_axis_code
from kora.audit.service import record_event
from kora.core.errors import BusinessRuleError, ConflictError, ForbiddenError, NotFoundError
from kora.db.tenant import bind_tenant
from kora.models.analytics import AnalyticAxis
from kora.models.identity import User
from kora.tenancy.access import resolve_role
from kora.tenancy.permissions import Permission, permissions_for


def list_axes(
    session: Session,
    user: User,
    company_id: uuid.UUID,
    *,
    active_only: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> list[AnalyticAxis]:
    role = resolve_role(session, user, company_id)
    if role is None:
        raise NotFoundError("Dossier introuvable.")
    if not user.is_active or Permission.ENTRIES_READ not in permissions_for(role):
        raise ForbiddenError("Votre rôle ne permet pas cette action.")
    bind_tenant(session, company_id)
    if not 1 <= limit <= 200 or offset < 0:
        raise BusinessRuleError("Pagination invalide.")
    query = select(AnalyticAxis).where(AnalyticAxis.tenant_id == company_id)
    if active_only:
        query = query.where(AnalyticAxis.is_active.is_(True))
    return list(
        session.scalars(
            query.order_by(AnalyticAxis.code, AnalyticAxis.id).limit(limit).offset(offset)
        )
    )


def create_axis(
    session: Session, user: User, company_id: uuid.UUID, *, code: str, label: str
) -> uuid.UUID:
    """Création et audit dans la transaction de l'appelant ; code normalisé."""
    role = resolve_role(session, user, company_id)
    if role is None:
        raise NotFoundError("Dossier introuvable.")
    if not user.is_active or Permission.ENTRIES_WRITE not in permissions_for(role):
        raise ForbiddenError("Votre rôle ne permet pas cette action.")
    bind_tenant(session, company_id)
    try:
        code = normalize_axis_code(code)
    except ValueError as exc:
        raise BusinessRuleError("Code ou désignation invalide.") from exc
    label = label.strip()
    if not 1 <= len(label) <= 200:
        raise BusinessRuleError("Code ou désignation invalide.")
    if "\x00" in label:
        raise BusinessRuleError("Code ou désignation invalide.")
    axis_id = session.scalar(
        insert(AnalyticAxis)
        .values(tenant_id=company_id, code=code, label=label, is_active=True)
        .on_conflict_do_nothing(index_elements=["tenant_id", "code"])
        .returning(AnalyticAxis.id)
    )
    if axis_id is None:
        raise ConflictError("Code d'axe déjà utilisé.")
    if not isinstance(axis_id, uuid.UUID):
        raise RuntimeError("Identifiant d'axe invalide.")
    record_event(
        session,
        action="analytic_axis.created",
        entity_type="analytic_axis",
        entity_id=axis_id,
        actor_user_id=user.id,
        payload={"code": code, "label": label},
    )
    return axis_id
