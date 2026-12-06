from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.accounting.analytic_centers import create_center
from kora.accounting.analytic_export import read_analytic_document
from kora.accounting.analytic_record import record_allocation
from kora.core.errors import NotFoundError
from kora.db.tenant import bind_tenant
from kora.exports.pdf import render as render_pdf
from kora.exports.xlsx import render as render_xlsx
from kora.models.identity import User
from kora.models.ledger import JournalLine
from kora.models.organization import FiscalYear
from tests.conftest import CompanyFixture
from tests.ledger_helpers import Ledger


def test_export_analytique(
    db: Session, client: TestClient, make_company: Callable[..., CompanyFixture]
) -> None:
    mine, other = make_company(), make_company()
    Ledger(client, mine).posted([("571", 101, 0), ("701", 0, 101)], journal="VT")
    bind_tenant(db, mine.id)
    year = db.scalars(select(FiscalYear.id).where(FiscalYear.tenant_id == mine.id)).one()
    line = db.scalars(
        select(JournalLine).where(JournalLine.tenant_id == mine.id, JournalLine.credit == 101)
    ).one()
    user = db.get_one(User, mine.owner.id)
    center_id = create_center(db, user, mine.id, code="A", label="Production")
    record_allocation(db, user, mine.id, line.id, weights={center_id: 1})
    db.commit()
    document = read_analytic_document(user, mine.id, year)
    assert document.sections[0].rows[0].cells == ("A", "Production", -101)
    assert render_pdf(document).startswith(b"%PDF-")
    assert render_xlsx(document).startswith(b"PK")
    with pytest.raises(NotFoundError):
        read_analytic_document(user, other.id, year)
