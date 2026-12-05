"""Simulation de ventilation sur des centres autorisés, sans écriture comptable."""

import uuid
from collections.abc import Mapping

from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.accounting.analytic_allocation import allocate_amount
from kora.core.errors import BusinessRuleError, ForbiddenError, NotFoundError
from kora.db.tenant import bind_tenant
from kora.models.analytics import AnalyticCenter
from kora.models.identity import User
from kora.tenancy.access import resolve_role
from kora.tenancy.permissions import Permission, permissions_for


def preview_allocation(
    session: Session,
    user: User,
    company_id: uuid.UUID,
    *,
    amount: int,
    weights: Mapping[uuid.UUID, int],
) -> dict[uuid.UUID, int]:
    """Ordre déterministe des UUID et conservation exacte du montant."""
    role = resolve_role(session, user, company_id)
    if role is None:
        raise NotFoundError("Dossier introuvable.")
    if not user.is_active or Permission.ENTRIES_READ not in permissions_for(role):
        raise ForbiddenError("Votre rôle ne permet pas cette action.")
    bind_tenant(session, company_id)
    if not 1 <= len(weights) <= 200:
        raise BusinessRuleError("Nombre de centres invalide.")
    ids = sorted(weights)
    found = set(
        session.scalars(
            select(AnalyticCenter.id).where(
                AnalyticCenter.tenant_id == company_id, AnalyticCenter.id.in_(ids)
            )
        )
    )
    if found != set(ids):
        raise NotFoundError("Centre analytique introuvable.")
    try:
        values = allocate_amount(amount, [weights[center_id] for center_id in ids])
    except ValueError as exc:
        raise BusinessRuleError(str(exc)) from exc
    return dict(zip(ids, values, strict=True))
