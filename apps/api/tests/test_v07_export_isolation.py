"""V07: verify tenant and resource boundaries for internal financial exports."""

import uuid
from collections.abc import Callable
from datetime import date

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.accounting.analytic_export import read_analytic_document
from kora.accounting.asset_creation import AssetInput, create_asset
from kora.accounting.asset_export import read_depreciation_document
from kora.accounting.budget_export import read_budget_document
from kora.core.errors import NotFoundError
from kora.db.tenant import bind_tenant
from kora.models.identity import User
from kora.models.organization import FiscalYear
from tests.conftest import CompanyFixture


def test_foreign_fiscal_year_is_not_exportable(
    db: Session, make_company: Callable[..., CompanyFixture]
) -> None:
    mine, other = make_company(), make_company()
    bind_tenant(db, other.id)
    foreign_year = db.scalars(
        select(FiscalYear.id).where(FiscalYear.tenant_id == other.id)
    ).one()
    bind_tenant(db, mine.id)
    user = db.get_one(User, mine.owner.id)
    for reader in (read_budget_document, read_analytic_document):
        with pytest.raises(NotFoundError):
            reader(user, mine.id, foreign_year)
        with pytest.raises(NotFoundError):
            reader(user, mine.id, uuid.uuid4())


def test_foreign_asset_is_not_exportable_from_owned_company(
    db: Session, make_company: Callable[..., CompanyFixture]
) -> None:
    mine, other = make_company(), make_company()
    owner = db.get_one(User, other.owner.id)
    asset_id = create_asset(
        db,
        owner,
        other.id,
        AssetInput("IMM-V07", "Matériel", date(2026, 1, 1), 100, 0, 3),
    )
    db.commit()
    user = db.get_one(User, mine.owner.id)
    with pytest.raises(NotFoundError):
        read_depreciation_document(user, mine.id, asset_id)
