from collections.abc import Callable

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.accounting.analytic_centers import create_center
from kora.core.errors import BusinessRuleError, ConflictError, ForbiddenError, NotFoundError
from kora.db.tenant import bind_tenant
from kora.models.analytics import AnalyticCenter
from kora.models.audit import AuditEvent
from kora.models.identity import CompanyMembership, User
from kora.tenancy.roles import Role
from tests.conftest import CompanyFixture, UserFixture


def test_creation_centre(
    db: Session,
    make_company: Callable[..., CompanyFixture],
    make_user: Callable[..., UserFixture],
) -> None:
    mine, other = make_company(), make_company()
    reader = make_user()
    db.add(CompanyMembership(company_id=mine.id, user_id=reader.id, role=Role.PME_LECTEUR))
    db.commit()
    user = db.get_one(User, mine.owner.id)
    with pytest.raises(NotFoundError):
        create_center(db, user, other.id, code="PROD", label="Production")
    with pytest.raises(ForbiddenError):
        create_center(db, db.get_one(User, reader.id), mine.id, code="PROD", label="Production")
    with pytest.raises(BusinessRuleError):
        create_center(db, user, mine.id, code=" ", label="Production")
    with pytest.raises(BusinessRuleError):
        create_center(db, user, mine.id, code="P\x00", label="Production")
    center_id = create_center(db, user, mine.id, code=" PROD ", label="Production")
    assert db.get_one(AnalyticCenter, center_id).code == "PROD"
    with pytest.raises(ConflictError):
        create_center(db, user, mine.id, code="PROD", label="Production")
    query = select(AuditEvent).where(
        AuditEvent.tenant_id == mine.id,
        AuditEvent.action == "analytic_center.created",
        AuditEvent.entity_id == str(center_id),
    )
    assert db.scalars(query).one().payload == {"code": "PROD", "label": "Production"}
    db.rollback()
    bind_tenant(db, mine.id)
    assert db.get(AnalyticCenter, center_id) is None
    assert db.scalars(query).first() is None
