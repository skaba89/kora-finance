"""Parcours D07 opt-in, sur une pile Kora jetable et une Gateway HTTP isolée."""

import hashlib
import os
import re
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from io import BytesIO
from uuid import uuid4

import pytest
from dsig_gateway import GatewayClient, GatewayError
from dsig_gateway.integrations.invoice_review import (
    InvoiceDraft,
    PostingAccounts,
    extract_invoice,
    is_duplicate,
    suggest_posting,
)
from dsig_gateway.types import (
    OcrResult,
    QualityCandidate,
    QualityDecisionCreate,
    QualityDossierCreate,
)
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont
from pydantic import SecretStr
from sqlalchemy import Engine, select, text

from kora.core.config import get_settings
from kora.models.ledger import JournalEntry, JournalLine, JournalSequence
from tests.conftest import CompanyFixture, Mailbox
from tests.ledger_helpers import Ledger

GATEWAY = "http://dsig-kora-d07-gateway:8000"
READER_FIELDS = {
    "reference": "numero",
    "issued_on": "date_document",
    "currency": "devise",
    "net": "montant_ht",
    "tax": "tva",
    "total": "montant_ttc",
}


def _scan(*, conflict: bool, reference: str = "D07-001") -> tuple[bytes, date]:
    issued_on = datetime.now(UTC).date() - timedelta(days=1)
    lines = [
        "Facture de recette synthétique",
        "Fournisseur : Atelier D07",
        f"Facture N° : {reference}",
        f"Date : {issued_on:%d/%m/%Y}",
        "Devise : GNF",
        "Total HT : 1250000 GNF",
        "TVA : 225000 GNF",
        "Total TTC : 1475000 GNF",
    ]
    if conflict:
        lines.append("Net à payer : 1575000 GNF")
    image = Image.new("RGB", (1700, 100 + 90 * len(lines)), "white")
    font = ImageFont.truetype("DejaVuSans.ttf", 52)
    draw = ImageDraw.Draw(image)
    for index, line in enumerate(lines):
        draw.text((40, 35 + 90 * index), line, font=font, fill="black")
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue(), issued_on


def _snapshot(engine: Engine, tenant: object) -> tuple[tuple[object, ...], ...]:
    statements = (
        select(JournalEntry.__table__).order_by(JournalEntry.id),
        select(JournalLine.__table__).order_by(JournalLine.id),
        select(JournalSequence.__table__).order_by(
            JournalSequence.journal_id, JournalSequence.fiscal_year_id
        ),
    )
    with engine.connect() as connection:
        connection.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(tenant)})
        return tuple(
            tuple(connection.execute(stmt.where(stmt.selected_columns.tenant_id == tenant)).all())
            for stmt in statements
        )


def _get_credential(name: str) -> str:
    value = os.environ.get(name, "")
    if len(value) < 32:
        pytest.fail(f"{name} doit contenir une clé synthétique de la pile D07.")
    return value


def _check_invoice(invoice: InvoiceDraft, date_expected: date) -> None:
    assert invoice.issues == ()
    assert invoice.issued_on == date_expected
    assert invoice.currency == "GNF"
    assert invoice.net == Decimal("1250000")
    assert invoice.tax == Decimal("225000")
    assert invoice.total == Decimal("1475000") == invoice.net + invoice.tax
    assert all(isinstance(amount, Decimal) for amount in (invoice.net, invoice.tax, invoice.total))


def _quality_candidates(invoice: InvoiceDraft, result: OcrResult) -> list[QualityCandidate]:
    pages = {page["number"]: page for page in result["pages"]}
    return [
        {
            "field": READER_FIELDS[item.field],
            "raw": (
                invoice.reference or ""
                if item.field == "reference"
                else item.excerpt.partition(":")[2].strip().removesuffix(" GNF")
            ),
            "confidence": round(pages[item.page].get("confidence") or 0),
            "origin": "ocr",
            "page": item.page,
            "method": pages[item.page]["method"],
            "evidence_sha256": hashlib.sha256(item.excerpt.encode("utf-8")).hexdigest(),
        }
        for item in invoice.evidence
        if item.field in READER_FIELDS
    ]


def _check_quality(
    producer: GatewayClient,
    reviewer: GatewayClient,
    candidates: list[QualityCandidate],
    document_digest: str,
) -> None:
    original: QualityDossierCreate = {
        "reference": f"d07-{uuid4().hex}",
        "version": 1,
        "policy_id": "kora-finance.invoice",
        "candidates": candidates,
        "document_sha256": document_digest,
    }
    first = producer.quality_submit(original)
    assert first["assessment"]["decision"] in {"review", "blocked"}
    confirmed_total = next(
        candidate
        for candidate in candidates
        if candidate["field"] == "montant_ttc" and candidate["raw"] == "1475000"
    )
    corrected = producer.quality_submit(
        {
            **original,
            "version": 2,
            "previous_digest": first["digest"],
            "corrections": [
                {
                    "field": "montant_ttc",
                    "raw": "1475000",
                    "page": 1,
                    "evidence_sha256": confirmed_total["evidence_sha256"],
                }
            ],
        }
    )
    assert corrected["version"] == 2
    assert corrected["digest"] != first["digest"]
    report = corrected["assessment"]
    assert report["document_sha256"] == document_digest
    assert report["previous_digest"] == first["digest"]
    assert report["corrected_fields"] == ["montant_ttc"]
    assert report["decision"] == "review"
    assert report["human_validation_required"]
    assert any(
        issue["code"] == "verify_ocr_original" and issue["field"] == "date_document"
        for issue in report["issues"]
    )
    approval: QualityDecisionCreate = {
        "digest": corrected["digest"],
        "approve": True,
        "acknowledged": sorted(issue["id"] for issue in report["issues"]),
    }
    with pytest.raises(GatewayError) as obsolete:
        reviewer.quality_decide(corrected["id"], {**approval, "digest": first["digest"]})
    assert obsolete.value.status == 409
    with pytest.raises(GatewayError) as superseded:
        reviewer.quality_decide(first["id"], {**approval, "digest": first["digest"]})
    assert superseded.value.status == 409
    with pytest.raises(GatewayError) as same_actor:
        producer.quality_decide(corrected["id"], approval)
    assert same_actor.value.status == 403
    with pytest.raises(GatewayError) as missing_acknowledgement:
        reviewer.quality_decide(corrected["id"], {**approval, "acknowledged": []})
    assert missing_acknowledgement.value.status == 422
    decision = reviewer.quality_decide(corrected["id"], approval)
    assert decision["decision"] == "approved"
    assert decision["reviewer"] != decision["submitted_by"]
    assert reviewer.quality_history(corrected["id"])["decisions"] == [decision]


def _check_financial_draft(invoice: InvoiceDraft, conflicting_invoice: InvoiceDraft) -> None:
    assert conflicting_invoice.total is None
    assert "ambiguous_total" in conflicting_invoice.issues
    assert conflicting_invoice.sha256 != invoice.sha256
    assert is_duplicate(conflicting_invoice, [invoice.fingerprint])
    accounts = PostingAccounts("601", "401", "445")
    with pytest.raises(ValueError, match="doublon"):
        suggest_posting(invoice, "Achats synthétiques", accounts, [invoice.fingerprint])
    draft = suggest_posting(invoice, "Achats synthétiques", accounts, [])
    assert [(line.account, line.debit, line.credit) for line in draft.lines] == [
        ("601", Decimal("1250000"), Decimal(0)),
        ("445", Decimal("225000"), Decimal(0)),
        ("401", Decimal(0), Decimal("1475000")),
    ]


def _check_degraded_reading(
    client: TestClient,
    ledger: Ledger,
    mailbox: Mailbox,
    monkeypatch: pytest.MonkeyPatch,
    *,
    reading_url: str,
    reading: dict[str, object],
    upload: Callable[[bytes, str], tuple[int, str]],
) -> None:
    headers = ledger.company.headers
    settings = get_settings()
    monkeypatch.setattr(settings, "ai_gateway_url", "http://127.0.0.1:1")
    monkeypatch.setattr(settings, "ai_gateway_timeout_seconds", 5)
    assert client.post(reading_url, headers=headers).status_code == 200
    assert client.get(reading_url, headers=headers).json() == reading
    degraded_scan, _ = _scan(conflict=False, reference="D07-002")
    created, new_attachment = upload(degraded_scan, "d07-mode-degrade.png")
    assert created == 201
    unavailable_url = f"{ledger.base}/attachments/{new_attachment}/reading"
    assert client.post(unavailable_url, headers=headers).status_code == 202
    mailbox.deliver()
    unavailable = client.get(unavailable_url, headers=headers).json()
    assert unavailable["status"] == "failed"
    assert unavailable["error_code"] == "unavailable"


@pytest.fixture
def gateway_credentials(monkeypatch: pytest.MonkeyPatch) -> tuple[str, str]:
    assert re.fullmatch(r"[a-f0-9]{40}", os.environ.get("D07_GATEWAY_SHA", ""))
    assert re.fullmatch(r"sha256:[a-f0-9]{64}", os.environ.get("D07_GATEWAY_DIGEST", ""))
    producer = _get_credential("D07_GATEWAY_PRODUCER_KEY")
    reviewer = _get_credential("D07_GATEWAY_REVIEWER_KEY")
    assert producer != reviewer
    settings = get_settings()
    assert not settings.ai_reading_enabled
    assert not settings.is_production
    monkeypatch.setattr(settings, "ai_reading_enabled", True)
    monkeypatch.setattr(settings, "ai_gateway_url", GATEWAY)
    monkeypatch.setattr(settings, "ai_gateway_key", SecretStr(producer))
    return producer, reviewer


def test_kora_document_quality_against_candidate(
    *,
    client: TestClient,
    make_company: Callable[..., CompanyFixture],
    mailbox: Mailbox,
    monkeypatch: pytest.MonkeyPatch,
    owner_engine: Engine,
    gateway_credentials: tuple[str, str],
) -> None:
    producer_key, reviewer_key = gateway_credentials
    ledger = Ledger(client, make_company())
    entry = ledger.create([("571", 1_475_000, 0), ("701", 0, 1_475_000)])
    assert entry.status_code == 201
    entry_url = f"{ledger.base}/entries/{entry.json()['id']}"
    headers = ledger.company.headers
    before = client.get(entry_url, headers=headers).json()
    assert before["status"] == "DRAFT"
    database_before = _snapshot(owner_engine, ledger.company.id)
    assert len(database_before[0]) == 1
    assert len(database_before[1]) == 2

    def upload(scan: bytes, filename: str) -> tuple[int, str]:
        response = client.post(
            f"{entry_url}/attachments",
            params={"filename": filename},
            content=scan,
            headers={**headers, "Content-Type": "image/png"},
        )
        assert response.status_code in {200, 201}
        return response.status_code, str(response.json()["id"])

    scan, date_expected = _scan(conflict=False)
    created, attachment_id = upload(scan, "d07-facture.png")
    assert created == 201
    assert upload(scan, "d07-facture.png") == (200, attachment_id)
    reading_url = f"{ledger.base}/attachments/{attachment_id}/reading"
    assert client.post(reading_url, headers=headers).status_code == 202
    mailbox.deliver()
    reading = client.get(reading_url, headers=headers).json()
    assert reading["status"] == "succeeded"
    assert reading["pages"] == 1
    assert 0 < reading["confidence_pct"] <= 100
    assert date_expected.isoformat() in reading["suggestions"]["dates"]
    assert "1475000" in reading["suggestions"]["amounts"]

    with (
        GatewayClient(GATEWAY, producer_key, max_retries=0) as producer,
        GatewayClient(GATEWAY, reviewer_key, max_retries=0) as reviewer,
    ):
        ocr = producer.extract("d07-facture.png", scan)
        invoice = extract_invoice(ocr, scan)
        _check_invoice(invoice, date_expected)
        conflict, _ = _scan(conflict=True)
        created, conflicting_id = upload(conflict, "d07-facture-contradictoire.png")
        assert created == 201
        conflicting_ocr = producer.extract("d07-facture-contradictoire.png", conflict)
        conflicting_invoice = extract_invoice(conflicting_ocr, conflict)

        # La confirmation est tirée du scan d'origine conservé par Kora.
        original = client.get(
            f"{ledger.base}/attachments/{conflicting_id}/content", headers=headers
        )
        assert original.status_code == 200
        assert original.content == conflict
        _check_quality(
            producer,
            reviewer,
            _quality_candidates(conflicting_invoice, conflicting_ocr),
            hashlib.sha256(original.content).hexdigest(),
        )
        _check_financial_draft(invoice, conflicting_invoice)

    _check_degraded_reading(
        client,
        ledger,
        mailbox,
        monkeypatch,
        reading_url=reading_url,
        reading=reading,
        upload=upload,
    )
    assert client.get(entry_url, headers=headers).json() == before
    assert _snapshot(owner_engine, ledger.company.id) == database_before
