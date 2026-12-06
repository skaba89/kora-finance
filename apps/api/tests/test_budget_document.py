from datetime import UTC, datetime
from uuid import UUID

from kora.accounting.budget_actuals import BudgetActual
from kora.accounting.budget_document import budget_document
from kora.exports.pdf import render as render_pdf
from kora.exports.xlsx import render as render_xlsx


def test_document_budget() -> None:
    document = budget_document(
        (
            BudgetActual(UUID(int=1), "601", 100, 120),
            BudgetActual(UUID(int=2), "602", 50, -10),
        ),
        company_name="Entreprise fictive",
        identifiers="",
        currency="GNF",
        period="2026",
        generated_at=datetime(2026, 12, 6, tzinfo=UTC),
    )
    assert [row.cells for row in document.sections[0].rows] == [
        ("601", 100, 120, -20),
        ("602", 50, -10, 60),
        ("Total", 150, 110, 40),
    ]
    assert render_pdf(document).startswith(b"%PDF-")
    assert render_xlsx(document).startswith(b"PK")
