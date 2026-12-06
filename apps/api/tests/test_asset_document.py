from datetime import UTC, datetime

from kora.accounting.asset_document import depreciation_document
from kora.exports.pdf import render as render_pdf
from kora.exports.xlsx import render as render_xlsx


def test_document_amortissement() -> None:
    document = depreciation_document(
        company_name="Entreprise fictive",
        identifiers="",
        currency="GNF",
        generated_at=datetime(2026, 12, 6, tzinfo=UTC),
        code="IMM-01",
        label="Matériel",
        cost=101,
        residual=1,
        periods=3,
    )
    rows = document.sections[0].rows
    assert [row.cells for row in rows] == [
        (1, 34, 34, 67),
        (2, 33, 67, 34),
        (3, 33, 100, 1),
        ("Total", 100, 100, 1),
    ]
    assert render_pdf(document).startswith(b"%PDF-")
    assert render_xlsx(document).startswith(b"PK")
