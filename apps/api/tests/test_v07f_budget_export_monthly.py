"""V07f : budget et réalisé mensuels dans l'export budgétaire (profil V07e ou linéaire)."""

from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.accounting.budget_actuals import BudgetActual
from kora.accounting.budget_creation import create_budget
from kora.accounting.budget_document import MonthlyBudgetLine, budget_document
from kora.accounting.budget_export import read_budget_document
from kora.accounting.budget_phasing import set_phasing
from kora.core.errors import NotFoundError
from kora.db.tenant import bind_tenant
from kora.exports.document import Document
from kora.exports.pdf import render as render_pdf
from kora.exports.xlsx import render as render_xlsx
from kora.models.accounting import Account
from kora.models.identity import User
from kora.models.organization import FiscalYear
from tests.conftest import CompanyFixture
from tests.ledger_helpers import Ledger

MakeCompany = Callable[..., CompanyFixture]


def _document(monthly: tuple[MonthlyBudgetLine, ...] = ()) -> Document:
    return budget_document(
        (BudgetActual(UUID(int=1), "601", 100, 120),),
        monthly=monthly,
        company_name="Entreprise fictive",
        identifiers="",
        currency="GNF",
        period="2026",
        generated_at=datetime(2026, 12, 6, tzinfo=UTC),
    )


def test_section_mensuelle_et_compatibilite() -> None:
    # Sans détail mensuel : document V07d à l'identique (une section).
    assert len(_document().sections) == 1
    document = _document(
        (
            MonthlyBudgetLine("2026-01", "601", 60, 120),
            MonthlyBudgetLine("2026-02", "601", 40, 0),
        )
    )
    assert document.sections[0].rows[0].cells == ("601", 100, 120, -20)
    detail = document.sections[1]
    assert detail.title == "Budget et réalisé mensuels"
    assert [row.cells for row in detail.rows] == [
        ("2026-01", "601", 60, 120, -60),
        ("2026-02", "601", 40, 0, 40),
        ("Total", "", 100, 120, -20),
    ]
    assert render_pdf(document).startswith(b"%PDF-")
    assert render_xlsx(document).startswith(b"PK")


def _budget(
    db: Session, company: CompanyFixture, number: str, amount: int
) -> tuple[User, UUID, UUID]:
    bind_tenant(db, company.id)
    year = db.scalars(select(FiscalYear.id).where(FiscalYear.tenant_id == company.id)).one()
    account = db.scalars(
        select(Account.id).where(Account.tenant_id == company.id, Account.number == number)
    ).one()
    user = db.get_one(User, company.owner.id)
    budget = create_budget(
        db, user, company.id, fiscal_year_id=year, account_id=account, amount=amount
    )
    db.commit()
    return user, year, budget


def test_export_mensuel_lineaire_puis_saisonnier(
    db: Session, client: TestClient, make_company: MakeCompany
) -> None:
    mine, other = make_company(), make_company()
    user, year, budget = _budget(db, mine, "601", 365)
    Ledger(client, mine).posted(
        [("601", 50, 0), ("571", 0, 50)], journal="AC", entry_date="2026-02-10"
    )

    # Linéaire en jours : 31 en janvier, 28 en février, total exact 365.
    detail = read_budget_document(user, mine.id, year).sections[1]
    lines = detail.rows[:-1]
    assert len(lines) == 12
    assert lines[0].cells == ("2026-01", "601", 31, 0, 31)
    assert lines[1].cells == ("2026-02", "601", 28, 50, -22)
    assert detail.rows[-1].cells == ("Total", "", 365, 50, 315)

    # Profil saisonnier : tout en décembre.
    bind_tenant(db, mine.id)
    set_phasing(db, user, mine.id, budget, weights=[0] * 11 + [1], expected_version=0)
    db.commit()
    document = read_budget_document(user, mine.id, year)
    lines = document.sections[1].rows[:-1]
    assert [row.cells[2] for row in lines] == [0] * 11 + [365]
    assert lines[1].cells == ("2026-02", "601", 0, 50, -50)
    assert document.sections[1].rows[-1].cells == ("Total", "", 365, 50, 315)
    # Synthèse annuelle inchangée.
    assert document.sections[0].rows[0].cells == ("601", 365, 50, 315)

    with pytest.raises(NotFoundError):
        read_budget_document(user, other.id, year)


def test_export_mensuel_plusieurs_comptes_isole(
    db: Session, client: TestClient, make_company: MakeCompany
) -> None:
    mine, other = make_company(), make_company()
    user, year, _ = _budget(db, mine, "601", 1200)
    _budget(db, mine, "605", 1001)
    # Un autre dossier avec ses propres écritures : jamais présentes dans mon export.
    _budget(db, other, "601", 999)
    Ledger(client, other).posted(
        [("601", 777, 0), ("571", 0, 777)], journal="AC", entry_date="2026-01-05"
    )
    Ledger(client, mine).posted(
        [("605", 10, 0), ("571", 0, 10)], journal="AC", entry_date="2026-01-05"
    )
    detail = read_budget_document(user, mine.id, year).sections[1]
    lines = [row.cells for row in detail.rows[:-1]]
    assert len(lines) == 24
    assert lines[:2] == [("2026-01", "601", 102, 0, 102), ("2026-01", "605", 85, 10, 75)]
    assert detail.rows[-1].cells == ("Total", "", 2201, 10, 2191)
    assert sum(int(str(cells[3])) for cells in lines) == 10  # 777 de l'autre dossier exclu
