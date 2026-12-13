"""Valeurs d'un axe analytique (PROJET → P1, P2…) : création auditée et liste."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from kora.accounting.analytic_axis_access import authorize, check_page, get_axis
from kora.accounting.axis_identity import normalize_axis_code
from kora.audit.service import record_event
from kora.core.errors import BusinessRuleError, ConflictError
from kora.models.analytics import AnalyticAxisValue
from kora.models.identity import User
from kora.tenancy.permissions import Permission


def list_values(
    session: Session,
    user: User,
    company_id: uuid.UUID,
    axis_id: uuid.UUID,
    *,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[AnalyticAxisValue], int]:
    """Page de valeurs et nombre total."""
    authorize(session, user, company_id, Permission.ENTRIES_READ)
    check_page(limit, offset)
    get_axis(session, company_id, axis_id)
    query = select(AnalyticAxisValue).where(
        AnalyticAxisValue.tenant_id == company_id, AnalyticAxisValue.axis_id == axis_id
    )
    total = int(session.scalar(select(func.count()).select_from(query.subquery())) or 0)
    values = session.scalars(
        query.order_by(AnalyticAxisValue.code, AnalyticAxisValue.id).limit(limit).offset(offset)
    )
    return list(values), total


def create_value(
    session: Session,
    user: User,
    company_id: uuid.UUID,
    axis_id: uuid.UUID,
    *,
    code: str,
    label: str,
) -> uuid.UUID:
    """Création et audit dans la transaction de l'appelant ; code normalisé comme les axes."""
    authorize(session, user, company_id, Permission.ENTRIES_WRITE)
    axis = get_axis(session, company_id, axis_id, active=True)
    try:
        code = normalize_axis_code(code)
    except ValueError as exc:
        raise BusinessRuleError("Code ou désignation invalide.") from exc
    label = label.strip()
    if not 1 <= len(label) <= 200 or "\x00" in label or "\x00" in code:
        raise BusinessRuleError("Code ou désignation invalide.")
    value_id = uuid.uuid4()
    inserted = session.scalar(
        insert(AnalyticAxisValue)
        .values(id=value_id, tenant_id=company_id, axis_id=axis_id, code=code, label=label)
        .on_conflict_do_nothing(index_elements=["tenant_id", "axis_id", "code"])
        .returning(AnalyticAxisValue.id)
    )
    if inserted is None:
        raise ConflictError("Code de valeur déjà utilisé sur cet axe.")
    record_event(
        session,
        action="analytic_axis_value.created",
        entity_type="analytic_axis_value",
        entity_id=value_id,
        actor_user_id=user.id,
        payload={"axis": axis.code, "code": code, "label": label},
    )
    return value_id
