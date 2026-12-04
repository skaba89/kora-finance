from collections.abc import Callable
from datetime import date

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from kora.db.tenant import bind_tenant
from kora.models.assets import FixedAsset
from tests.conftest import CompanyFixture


def test_registre_isole(
    db: Session, owner_engine: Engine, make_company: Callable[..., CompanyFixture]
) -> None:
    mine, other = make_company(), make_company()
    with Session(owner_engine) as owner:
        for company in (mine, other):
            bind_tenant(owner, company.id)
            owner.add(
                FixedAsset(
                    tenant_id=company.id,
                    code="MAT-001",
                    label="Matériel",
                    acquired_on=date(2026, 12, 4),
                    currency="GNF",
                    cost=100,
                    residual=10,
                    periods=3,
                )
            )
            owner.flush()
        owner.commit()
    bind_tenant(db, mine.id)
    rows = db.scalars(select(FixedAsset)).all()
    assert len(rows) == 1
    assert rows[0].tenant_id == mine.id
    assert rows[0].cost == 100
    bind_tenant(db, None)
    assert db.scalars(select(FixedAsset)).all() == []
