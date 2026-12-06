from collections.abc import Callable
from datetime import date
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader
from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.accounting.funding_service import generate_funding_pdf, generate_funding_xlsx
from kora.core.errors import BusinessRuleError, NotFoundError
from kora.db.tenant import bind_tenant
from kora.models.identity import User
from kora.models.organization import FiscalYear
from tests.conftest import CompanyFixture
from tests.ledger_helpers import Ledger


def test_financement_depuis_comptabilite(
    db: Session, client: TestClient, make_company: Callable[..., CompanyFixture]
) -> None:
    mine, other = make_company(), make_company()
    ledger = Ledger(client, mine)
    ledger.posted([("571", 100, 0), ("701", 0, 100)], journal="VT")
    bind_tenant(db, mine.id)
    year = db.scalars(select(FiscalYear).where(FiscalYear.tenant_id == mine.id)).one()
    user = db.get_one(User, mine.owner.id)
    content = generate_funding_pdf(user, mine.id, year.id)
    assert content.startswith(b"%PDF-")
    text = " ".join(page.extract_text() for page in PdfReader(BytesIO(content)).pages)
    assert "Chiffre d'affaires" in text
    assert "100" in text
    assert generate_funding_xlsx(user, mine.id, year.id).startswith(b"PK")
    with pytest.raises(NotFoundError):
        generate_funding_xlsx(user, other.id, year.id)
    with pytest.raises(NotFoundError):
        generate_funding_pdf(user, other.id, year.id)
    with pytest.raises(BusinessRuleError):
        generate_funding_pdf(user, mine.id, year.id, date(2025, 1, 1))
