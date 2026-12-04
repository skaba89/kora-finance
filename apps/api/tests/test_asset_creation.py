from collections.abc import Callable
from datetime import date

import pytest
from sqlalchemy.orm import Session

from kora.accounting.asset_creation import AssetInput, create_asset
from kora.core.errors import ConflictError, ForbiddenError, NotFoundError
from kora.db.tenant import bind_tenant
from kora.models.assets import FixedAsset
from kora.models.identity import CompanyMembership, User
from kora.tenancy.roles import Role
from tests.conftest import CompanyFixture, UserFixture


def test_creation_immobilisation(
    db: Session,
    make_company: Callable[..., CompanyFixture],
    make_user: Callable[..., UserFixture],
) -> None:
    mine, other = make_company(), make_company()
    reader = make_user()
    db.add(CompanyMembership(company_id=mine.id, user_id=reader.id, role=Role.PME_LECTEUR))
    db.commit()
    user = db.get_one(User, mine.owner.id)
    data = AssetInput("MAT-001", "Matériel", date(2026, 12, 4), 100, 10, 3)
    with pytest.raises(NotFoundError):
        create_asset(db, user, other.id, data)
    with pytest.raises(ForbiddenError):
        create_asset(db, db.get_one(User, reader.id), mine.id, data)
    asset_id = create_asset(db, user, mine.id, data)
    row = db.get_one(FixedAsset, asset_id)
    assert row.cost == 100
    assert row.currency == "GNF"
    with pytest.raises(ConflictError):
        create_asset(db, user, mine.id, data)
    db.rollback()
    bind_tenant(db, mine.id)
    assert db.get(FixedAsset, asset_id) is None
