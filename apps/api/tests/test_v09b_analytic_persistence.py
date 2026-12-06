from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.accounting.analytic_centers import create_center
from kora.accounting.analytic_record import record_allocation
from kora.accounting.analytic_totals import read_center_totals
from kora.db.tenant import bind_tenant
from kora.models.identity import User
from kora.models.ledger import JournalLine
from kora.models.organization import FiscalYear
from tests.conftest import CompanyFixture
from tests.ledger_helpers import Ledger


def test_committed_analytic_totals_reconcile(
    db: Session, client: TestClient, make_company: Callable[..., CompanyFixture]
) -> None:
    company = make_company()
    Ledger(client, company).posted([("601", 101, 0), ("571", 0, 101)], journal="AC")
    bind_tenant(db, company.id)
    year = db.scalars(select(FiscalYear.id).where(FiscalYear.tenant_id == company.id)).one()
    line = db.scalars(
        select(JournalLine).where(JournalLine.tenant_id == company.id, JournalLine.debit == 101)
    ).one()
    line_id = line.id
    user = db.get_one(User, company.owner.id)
    first = create_center(db, user, company.id, code="A", label="Production")
    second = create_center(db, user, company.id, code="B", label="Distribution")
    amounts = record_allocation(db, user, company.id, line_id, weights={first: 1, second: 2})
    assert amounts == {first: 34, second: 67}
    db.commit()
    db.expire_all()
    bind_tenant(db, company.id)
    totals = read_center_totals(db, user, company.id, year)
    assert len(totals) == 2
    assert totals == read_center_totals(db, user, company.id, year)
    assert db.get_one(JournalLine, line_id).debit == 101
