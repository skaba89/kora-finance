from collections.abc import Callable

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from kora.accounting.analytic_query import list_centers
from kora.core.errors import BusinessRuleError, ForbiddenError, NotFoundError
from kora.db.tenant import bind_tenant
from kora.models.analytics import AnalyticCenter
from kora.models.identity import User
from tests.conftest import CompanyFixture


def test_consultation_centres(
    db: Session, owner_engine: Engine, make_company: Callable[..., CompanyFixture]
) -> None:
    mine, other = make_company(), make_company()
    with Session(owner_engine) as owner:
        for company in (mine, other):
            bind_tenant(owner, company.id)
            for code in ("B", "A"):
                owner.add(AnalyticCenter(tenant_id=company.id, code=code, label=code))
            owner.flush()
        owner.commit()
    user = db.get_one(User, mine.owner.id)
    rows = list_centers(db, user, mine.id, limit=1)
    assert [(row.tenant_id, row.code) for row in rows] == [(mine.id, "A")]
    assert [row.code for row in list_centers(db, user, mine.id, offset=1)] == ["B"]
    with pytest.raises(NotFoundError):
        list_centers(db, user, other.id)
    with pytest.raises(BusinessRuleError):
        list_centers(db, user, mine.id, limit=0)
    user.is_active = False
    with pytest.raises(ForbiddenError):
        list_centers(db, user, mine.id)
    db.rollback()
