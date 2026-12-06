from datetime import UTC, datetime
from uuid import UUID

from kora.accounting.analytic_document import analytic_document
from kora.accounting.analytic_totals import CenterTotal
from kora.exports.pdf import render as render_pdf
from kora.exports.xlsx import render as render_xlsx


def test_document_analytique() -> None:
    document = analytic_document(
        (
            CenterTotal(UUID(int=1), "A", "Production", 101),
            CenterTotal(UUID(int=2), "B", "Distribution", -34),
        ),
        company_name="Entreprise fictive",
        identifiers="",
        currency="GNF",
        period="2026",
        generated_at=datetime(2026, 12, 6, tzinfo=UTC),
    )
    assert [row.cells for row in document.sections[0].rows] == [
        ("A", "Production", 101),
        ("B", "Distribution", -34),
        ("", "Total ventilé", 67),
    ]
    assert render_pdf(document).startswith(b"%PDF-")
    assert render_xlsx(document).startswith(b"PK")
