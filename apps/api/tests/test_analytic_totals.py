from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.accounting.analytic_centers import create_center
from kora.accounting.analytic_record import record_allocation
from kora.accounting.analytic_totals import CenterTotal, read_center_totals
from kora.core.errors import NotFoundError
from kora.db.tenant import bind_tenant
from kora.models.identity import User
from kora.models.ledger import JournalLine
from kora.models.organization import FiscalYear
from tests.conftest import CompanyFixture
from tests.ledger_helpers import Ledger


def test_totaux_centres(
    db: Session, client: TestClient, make_company: Callable[..., CompanyFixture]
) -> None:
    mine, other = make_company(), make_company()
    Ledger(client, mine).posted([("571", 101, 0), ("701", 0, 101)], journal="VT")
    bind_tenant(db, mine.id)
    year = db.scalars(select(FiscalYear.id).where(FiscalYear.tenant_id == mine.id)).one()
    line = db.scalars(
        select(JournalLine).where(JournalLine.tenant_id == mine.id, JournalLine.debit == 101)
    ).one()
    user = db.get_one(User, mine.owner.id)
    center_id = create_center(db, user, mine.id, code="A", label="Production")
    assert read_center_totals(db, user, mine.id, year) == ()
    record_allocation(db, user, mine.id, line.id, weights={center_id: 1})
    assert read_center_totals(db, user, mine.id, year) == (
        CenterTotal(center_id, "A", "Production", 101),
    )
    with pytest.raises(NotFoundError):
        read_center_totals(db, user, other.id, year)
    db.rollback()


def test_totaux_centres_credit_et_repartition(
    db: Session, client: TestClient, make_company: Callable[..., CompanyFixture]
) -> None:
    company = make_company()
    Ledger(client, company).posted([("571", 101, 0), ("701", 0, 101)], journal="VT")
    bind_tenant(db, company.id)
    year = db.scalars(select(FiscalYear.id).where(FiscalYear.tenant_id == company.id)).one()
    line = db.scalars(
        select(JournalLine).where(
            JournalLine.tenant_id == company.id, JournalLine.credit == 101
        )
    ).one()
    user = db.get_one(User, company.owner.id)
    first = create_center(db, user, company.id, code="A", label="Production")
    second = create_center(db, user, company.id, code="B", label="Distribution")
    record_allocation(db, user, company.id, line.id, weights={first: 1, second: 2})
    assert read_center_totals(db, user, company.id, year) == (
        CenterTotal(first, "A", "Production", -34),
        CenterTotal(second, "B", "Distribution", -67),
    )
    db.rollback()
