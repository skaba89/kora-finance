from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.accounting.budget_creation import create_budget
from kora.accounting.budget_export import read_budget_document
from kora.core.errors import NotFoundError
from kora.db.tenant import bind_tenant
from kora.exports.pdf import render as render_pdf
from kora.exports.xlsx import render as render_xlsx
from kora.models.accounting import Account
from kora.models.identity import User
from kora.models.organization import FiscalYear
from tests.conftest import CompanyFixture
from tests.ledger_helpers import Ledger


def test_export_budget(
    db: Session, client: TestClient, make_company: Callable[..., CompanyFixture]
) -> None:
    mine, other = make_company(), make_company()
    bind_tenant(db, mine.id)
    year = db.scalars(select(FiscalYear.id).where(FiscalYear.tenant_id == mine.id)).one()
    account_id = db.scalars(
        select(Account.id).where(Account.tenant_id == mine.id, Account.number == "601")
    ).one()
    user = db.get_one(User, mine.owner.id)
    create_budget(db, user, mine.id, fiscal_year_id=year, account_id=account_id, amount=100)
    db.commit()
    Ledger(client, mine).posted([("601", 120, 0), ("571", 0, 120)], journal="AC")
    document = read_budget_document(user, mine.id, year)
    assert document.sections[0].rows[0].cells == ("601", 100, 120, -20)
    assert render_pdf(document).startswith(b"%PDF-")
    assert render_xlsx(document).startswith(b"PK")
    with pytest.raises(NotFoundError):
        read_budget_document(user, other.id, year)
