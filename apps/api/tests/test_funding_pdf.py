"""Qualification du rendu PDF réel du dossier de financement."""

from datetime import UTC, datetime
from io import BytesIO

from pypdf import PdfReader

from kora.accounting.funding_document import funding_document
from kora.exports.pdf import render
from tests.test_funding_snapshot import _snapshot


def test_financement_pdf() -> None:
    document = funding_document(
        _snapshot(),
        company_name="Entreprise test",
        identifiers="RCCM TEST",
        currency="GNF",
        generated_at=datetime(2026, 12, 4, tzinfo=UTC),
    )
    content = render(document)
    assert content.startswith(b"%PDF-")
    reader = PdfReader(BytesIO(content))
    assert len(reader.pages) >= 1
    text = " ".join(page.extract_text() for page in reader.pages)
    assert "Entreprise test" in text
    assert "RCCM TEST" in text
    assert "GNF" in text
    assert "Actif courant net" in text
    assert "Chiffre d'affaires" in text
    assert "Résultat net" in text
    assert "100" in text
    assert "-10" in text
    assert "décision de crédit" in text
