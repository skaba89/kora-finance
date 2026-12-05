from collections.abc import Callable

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.accounting.budget_actuals import BudgetActual, read_budget_actuals
from kora.accounting.budget_creation import create_budget
from kora.core.errors import NotFoundError
from kora.db.tenant import bind_tenant
from kora.models.accounting import Account
from kora.models.identity import User
from kora.models.organization import FiscalYear
from tests.conftest import CompanyFixture


def test_budget_actuals_without_entries(
    db: Session, make_company: Callable[..., CompanyFixture]
) -> None:
    mine, other = make_company(), make_company()
    bind_tenant(db, mine.id)
    year = db.scalars(select(FiscalYear.id).where(FiscalYear.tenant_id == mine.id)).one()
    account = db.scalars(
        select(Account)
        .where(Account.tenant_id == mine.id, Account.number.startswith("6"))
        .order_by(Account.number)
        .limit(1)
    ).one()
    user = db.get_one(User, mine.owner.id)
    assert read_budget_actuals(db, user, mine.id, year) == ()
    create_budget(db, user, mine.id, fiscal_year_id=year, account_id=account.id, amount=100)
    assert read_budget_actuals(db, user, mine.id, year) == (
        BudgetActual(account.id, account.number, 100, 0),
    )
    with pytest.raises(NotFoundError):
        read_budget_actuals(db, user, other.id, year)
    assert BudgetActual(account.id, account.number, 100, -20).remaining == 120
    assert BudgetActual(account.id, account.number, 100, 101).exceeded
    db.rollback()
