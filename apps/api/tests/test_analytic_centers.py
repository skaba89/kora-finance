from collections.abc import Callable

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from kora.db.tenant import bind_tenant
from kora.models.analytics import AnalyticCenter
from tests.conftest import CompanyFixture


def test_centres_isoles(
    db: Session, owner_engine: Engine, make_company: Callable[..., CompanyFixture]
) -> None:
    mine, other = make_company(), make_company()
    with Session(owner_engine) as owner:
        for company in (mine, other):
            bind_tenant(owner, company.id)
            owner.add(AnalyticCenter(tenant_id=company.id, code="PROD", label="Production"))
            owner.flush()
        owner.commit()
    bind_tenant(db, mine.id)
    rows = db.scalars(select(AnalyticCenter)).all()
    assert len(rows) == 1
    assert rows[0].tenant_id == mine.id
    assert rows[0].code == "PROD"
    bind_tenant(db, None)
    assert db.scalars(select(AnalyticCenter)).all() == []
