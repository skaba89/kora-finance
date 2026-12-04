"""Consultation autorisée du référentiel analytique."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.core.errors import BusinessRuleError, ForbiddenError, NotFoundError
from kora.db.tenant import bind_tenant
from kora.models.analytics import AnalyticCenter
from kora.models.identity import User
from kora.tenancy.access import resolve_role
from kora.tenancy.permissions import Permission, permissions_for


def list_centers(
    session: Session,
    user: User,
    company_id: uuid.UUID,
    *,
    limit: int = 50,
    offset: int = 0,
) -> list[AnalyticCenter]:
    role = resolve_role(session, user, company_id)
    if role is None:
        raise NotFoundError("Dossier introuvable.")
    if not user.is_active or Permission.ENTRIES_READ not in permissions_for(role):
        raise ForbiddenError("Votre rôle ne permet pas cette action.")
    bind_tenant(session, company_id)
    if not 1 <= limit <= 200 or offset < 0:
        raise BusinessRuleError("Pagination invalide.")
    return list(
        session.scalars(
            select(AnalyticCenter)
            .where(AnalyticCenter.tenant_id == company_id)
            .order_by(AnalyticCenter.code, AnalyticCenter.id)
            .limit(limit)
            .offset(offset)
        )
    )
