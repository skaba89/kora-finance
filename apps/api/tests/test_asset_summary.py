from collections.abc import Callable
from datetime import date

import pytest
from sqlalchemy.orm import Session

from kora.accounting.asset_creation import AssetInput, create_asset
from kora.accounting.asset_summary import AssetCurrencySummary, summarize_assets
from kora.core.errors import NotFoundError
from kora.models.identity import User
from tests.conftest import CompanyFixture


def test_synthese_registre(db: Session, make_company: Callable[..., CompanyFixture]) -> None:
    mine, other = make_company(), make_company()
    user = db.get_one(User, mine.owner.id)
    assert summarize_assets(db, user, mine.id) == ()
    create_asset(
        db,
        user,
        mine.id,
        AssetInput("MAT-1", "Matériel", date(2026, 3, 15), 100, 10, 3),
    )
    result = summarize_assets(db, user, mine.id)
    assert len(result) == 1
    assert result[0] == AssetCurrencySummary(result[0].currency, 1, 100, 10)
    assert result[0].depreciable_base == 90
    with pytest.raises(NotFoundError):
        summarize_assets(db, user, other.id)
    db.rollback()
