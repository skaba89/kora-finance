"""Catalogue des dimensions budgétaires (projet / département / site).

Persistance P08-C sans rattachement aux expense_budgets : les budgets par
compte restent inchangés. Scénarios et import hors périmètre de cette tranche.
"""

from __future__ import annotations

import uuid
from enum import StrEnum

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from kora.accounting.axis_identity import normalize_axis_code
from kora.audit.service import record_event
from kora.core.errors import BusinessRuleError, ConflictError, ForbiddenError, NotFoundError
from kora.db.tenant import bind_tenant
from kora.models.budgets import BudgetDimension
from kora.models.identity import User
from kora.tenancy.access import resolve_role
from kora.tenancy.permissions import Permission, permissions_for


class BudgetDimensionKind(StrEnum):
    PROJECT = "project"
    DEPARTMENT = "department"
    SITE = "site"


def list_dimensions(
    session: Session,
    user: User,
    company_id: uuid.UUID,
    *,
    kind: BudgetDimensionKind | None = None,
    active_only: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> list[BudgetDimension]:
    role = resolve_role(session, user, company_id)
    if role is None:
        raise NotFoundError("Dossier introuvable.")
    if not user.is_active or Permission.ENTRIES_READ not in permissions_for(role):
        raise ForbiddenError("Votre rôle ne permet pas cette action.")
    bind_tenant(session, company_id)
    if not 1 <= limit <= 200 or offset < 0:
        raise BusinessRuleError("Pagination invalide.")
    query = select(BudgetDimension).where(BudgetDimension.tenant_id == company_id)
    if kind is not None:
        query = query.where(BudgetDimension.kind == kind.value)
    if active_only:
        query = query.where(BudgetDimension.is_active.is_(True))
    return list(
        session.scalars(
            query.order_by(BudgetDimension.kind, BudgetDimension.code, BudgetDimension.id)
            .limit(limit)
            .offset(offset)
        )
    )


def create_dimension(
    session: Session,
    user: User,
    company_id: uuid.UUID,
    *,
    kind: BudgetDimensionKind,
    code: str,
    label: str,
) -> uuid.UUID:
    """Création et audit dans la transaction de l'appelant ; code normalisé."""
    role = resolve_role(session, user, company_id)
    if role is None:
        raise NotFoundError("Dossier introuvable.")
    if not user.is_active or Permission.ENTRIES_WRITE not in permissions_for(role):
        raise ForbiddenError("Votre rôle ne permet pas cette action.")
    bind_tenant(session, company_id)
    if not isinstance(kind, BudgetDimensionKind):
        raise BusinessRuleError("Nature de dimension invalide.")
    try:
        code = normalize_axis_code(code)
    except ValueError as exc:
        raise BusinessRuleError("Code ou désignation invalide.") from exc
    label = label.strip()
    if not 1 <= len(label) <= 200:
        raise BusinessRuleError("Code ou désignation invalide.")
    if "\x00" in label:
        raise BusinessRuleError("Code ou désignation invalide.")
    dimension_id = session.scalar(
        insert(BudgetDimension)
        .values(
            tenant_id=company_id,
            kind=kind.value,
            code=code,
            label=label,
            is_active=True,
        )
        .on_conflict_do_nothing(index_elements=["tenant_id", "kind", "code"])
        .returning(BudgetDimension.id)
    )
    if dimension_id is None:
        raise ConflictError("Code de dimension déjà utilisé pour cette nature.")
    if not isinstance(dimension_id, uuid.UUID):
        raise RuntimeError("Identifiant de dimension invalide.")
    record_event(
        session,
        action="budget_dimension.created",
        entity_type="budget_dimension",
        entity_id=dimension_id,
        actor_user_id=user.id,
        payload={"kind": kind.value, "code": code, "label": label},
    )
    return dimension_id
