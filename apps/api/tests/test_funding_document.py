from datetime import UTC, datetime

import pytest

from kora.accounting.funding_document import funding_document
from tests.test_funding_snapshot import _snapshot


def test_document_financement() -> None:
    document = funding_document(
        _snapshot(),
        company_name="Entreprise test",
        identifiers="",
        currency="GNF",
        generated_at=datetime(2026, 12, 4, tzinfo=UTC),
    )
    assert document.sections[0].rows[0].cells[1] == "3"
    assert document.sections[1].rows[0].cells[1] == 100
    assert document.sections[1].rows[2].cells[1] == -10
    assert document.currency == "GNF"


def test_document_refuse_bilan_incomplet() -> None:
    snapshot = _snapshot()
    snapshot.unmapped.append("999")
    with pytest.raises(ValueError, match="incomplets"):
        funding_document(
            snapshot,
            company_name="Entreprise test",
            identifiers="",
            currency="GNF",
            generated_at=datetime(2026, 12, 4, tzinfo=UTC),
        )
