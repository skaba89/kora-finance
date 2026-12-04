import uuid
from collections.abc import Callable
from datetime import date

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from kora.accounting.asset_service import list_assets, read_asset_schedule
from kora.core.errors import BusinessRuleError, ForbiddenError, NotFoundError
from kora.db.tenant import bind_tenant
from kora.models.assets import FixedAsset
from kora.models.identity import User
from tests.conftest import CompanyFixture


def test_consultation_registre(
    db: Session, owner_engine: Engine, make_company: Callable[..., CompanyFixture]
) -> None:
    mine, other = make_company(), make_company()
    asset_id = uuid.uuid4()
    with Session(owner_engine) as owner:
        bind_tenant(owner, mine.id)
        owner.add(
            FixedAsset(
                id=asset_id,
                tenant_id=mine.id,
                code="MAT-001",
                label="Matériel",
                acquired_on=date(2026, 12, 4),
                currency="GNF",
                cost=100,
                residual=10,
                periods=3,
            )
        )
        owner.commit()
    user = db.get_one(User, mine.owner.id)
    assert [row.id for row in list_assets(db, user, mine.id)] == [asset_id]
    assert list_assets(db, user, mine.id, offset=1) == []
    assert read_asset_schedule(db, user, mine.id, asset_id)[-1].carrying_amount == 10
    with pytest.raises(NotFoundError):
        read_asset_schedule(db, user, mine.id, uuid.uuid4())
    with pytest.raises(NotFoundError):
        list_assets(db, user, other.id)
    with pytest.raises(BusinessRuleError):
        list_assets(db, user, mine.id, limit=0)
    user.is_active = False
    with pytest.raises(ForbiddenError):
        list_assets(db, user, mine.id)
    db.rollback()
