"""Contrôles communs à la ventilation multi-axes : rôle, axe, poids."""

import uuid
from collections.abc import Mapping

from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.core.errors import BusinessRuleError, ForbiddenError, NotFoundError
from kora.db.tenant import bind_tenant
from kora.models.analytics import AnalyticAxis, AnalyticAxisValue
from kora.models.identity import User
from kora.tenancy.access import resolve_role
from kora.tenancy.permissions import Permission, permissions_for

MAX_WEIGHT = 1_000_000
MAX_VALUES = 200


def authorize(session: Session, user: User, company_id: uuid.UUID, permission: Permission) -> None:
    """Vérifie le rôle puis lie la session au dossier."""
    role = resolve_role(session, user, company_id)
    if role is None:
        raise NotFoundError("Dossier introuvable.")
    if not user.is_active or permission not in permissions_for(role):
        raise ForbiddenError("Votre rôle ne permet pas cette action.")
    bind_tenant(session, company_id)


def get_axis(
    session: Session, company_id: uuid.UUID, axis_id: uuid.UUID, *, active: bool = False
) -> AnalyticAxis:
    axis = session.scalar(
        select(AnalyticAxis).where(AnalyticAxis.tenant_id == company_id, AnalyticAxis.id == axis_id)
    )
    if axis is None:
        raise NotFoundError("Axe analytique introuvable.")
    if active and not axis.is_active:
        raise BusinessRuleError("Axe analytique inactif.")
    return axis


def check_weights(
    session: Session, company_id: uuid.UUID, axis_id: uuid.UUID, weights: Mapping[uuid.UUID, int]
) -> None:
    """Poids entiers strictement positifs sur des valeurs de l'axe, et d'aucun autre."""
    if not 1 <= len(weights) <= MAX_VALUES:
        raise BusinessRuleError("Nombre de valeurs invalide.")
    if any(type(w) is not int or not 1 <= w <= MAX_WEIGHT for w in weights.values()):
        raise BusinessRuleError("Poids invalides.")
    found = set(
        session.scalars(
            select(AnalyticAxisValue.id).where(
                AnalyticAxisValue.tenant_id == company_id,
                AnalyticAxisValue.axis_id == axis_id,
                AnalyticAxisValue.id.in_(weights),
            )
        )
    )
    if found != set(weights):
        raise NotFoundError("Valeur introuvable sur cet axe.")


def check_page(limit: int, offset: int) -> None:
    if not 1 <= limit <= MAX_VALUES or offset < 0:
        raise BusinessRuleError("Pagination invalide.")
