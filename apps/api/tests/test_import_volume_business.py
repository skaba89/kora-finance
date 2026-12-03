"""Qualification volumétrique du précontrôle métier, sans écritures."""

from collections.abc import Callable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from kora.accounting.import_service import precheck_import_for_company
from kora.accounting.import_validation import MAX_IMPORT_ROWS
from kora.db.tenant import bind_tenant
from kora.models.identity import User
from kora.models.ledger import JournalEntry
from tests.conftest import CompanyFixture
from tests.test_import_service import HEADER


def test_precheck_metier_100000_lignes(
    db: Session, make_company: Callable[..., CompanyFixture]
) -> None:
    company = make_company()
    user = db.get_one(User, company.owner.id)
    rows = [HEADER]
    for entry in range(MAX_IMPORT_ROWS // 2):
        rows.append(f"VT;{entry};2026-02-01;571;Vente;15000;0\n")
        rows.append(f"VT;{entry};2026-02-01;701;Vente;0;15000\n")
    content = "".join(rows).encode()
    report = precheck_import_for_company(
        user, company.id, content, file_format="csv", source_currency="GNF"
    )
    assert report.valid
    assert report.rows == 100_000
    assert report.entries == 50_000
    assert report.debit == report.credit == 750_000_000
    bind_tenant(db, company.id)
    assert db.scalar(select(func.count()).select_from(JournalEntry)) == 0
