import uuid
from collections.abc import Callable
from datetime import date

import pytest
from sqlalchemy.orm import Session

from kora.accounting.asset_creation import AssetInput, create_asset
from kora.accounting.asset_export import read_depreciation_document
from kora.core.errors import NotFoundError
from kora.models.identity import User
from tests.conftest import CompanyFixture


def test_export_immobilisation(
    db: Session, make_company: Callable[..., CompanyFixture]
) -> None:
    mine, other = make_company(), make_company()
    user = db.get_one(User, mine.owner.id)
    asset_id = create_asset(
        db,
        user,
        mine.id,
        AssetInput("IMM-01", "Matériel", date(2026, 1, 1), 101, 1, 3),
    )
    db.commit()
    document = read_depreciation_document(user, mine.id, asset_id)
    assert document.sections[0].rows[-1].cells == ("Total", 100, 100, 1)
    with pytest.raises(NotFoundError):
        read_depreciation_document(user, other.id, asset_id)
    with pytest.raises(NotFoundError):
        read_depreciation_document(user, mine.id, uuid.uuid4())
