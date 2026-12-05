from collections.abc import Callable

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.accounting.budget_creation import create_budget
from kora.core.errors import BusinessRuleError, ConflictError
from kora.db.tenant import bind_tenant
from kora.models.accounting import Account
from kora.models.budgets import ExpenseBudget
from kora.models.identity import User
from kora.models.organization import FiscalYear
from tests.conftest import CompanyFixture


def test_creation_budget(db: Session, make_company: Callable[..., CompanyFixture]) -> None:
    company = make_company()
    bind_tenant(db, company.id)
    year_id = db.scalars(select(FiscalYear.id).where(FiscalYear.tenant_id == company.id)).one()
    account_id = db.scalars(
        select(Account.id)
        .where(Account.tenant_id == company.id, Account.number.startswith("6"))
        .order_by(Account.number)
        .limit(1)
    ).one()
    user = db.get_one(User, company.owner.id)
    with pytest.raises(BusinessRuleError):
        create_budget(
            db, user, company.id, fiscal_year_id=year_id, account_id=account_id, amount=-1
        )
    budget_id = create_budget(
        db, user, company.id, fiscal_year_id=year_id, account_id=account_id, amount=100
    )
    assert db.get_one(ExpenseBudget, budget_id).amount == 100
    with pytest.raises(ConflictError):
        create_budget(
            db, user, company.id, fiscal_year_id=year_id, account_id=account_id, amount=200
        )
    db.rollback()
    bind_tenant(db, company.id)
    assert db.get(ExpenseBudget, budget_id) is None
