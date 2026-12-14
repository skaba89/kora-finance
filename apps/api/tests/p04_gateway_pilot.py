"""Pilote opt-in avec une vraie Gateway sur le réseau Docker de test Kora."""

import os
from collections.abc import Callable
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont
from pydantic import SecretStr

from kora.core.config import get_settings
from tests.conftest import CompanyFixture, Mailbox
from tests.ledger_helpers import Ledger

_LOCAL_GATEWAY = "http://dsig-kora-p04-gateway:8000"


def _facture_scan() -> bytes:
    image = Image.new("RGB", (1400, 360), "white")
    font = ImageFont.truetype("DejaVuSans.ttf", 55)
    draw = ImageDraw.Draw(image)
    draw.text((40, 35), "Facture de recette Kora", font=font, fill="black")
    draw.text((40, 115), "Date : 05/12/2026", font=font, fill="black")
    draw.text((40, 195), "Net à payer : 1 475 000 GNF", font=font, fill="black")
    result = BytesIO()
    image.save(result, format="PNG")
    return result.getvalue()


def _configurer_gateway(monkeypatch: pytest.MonkeyPatch) -> None:
    key = os.environ.get("KORA_P04_GATEWAY_KEY", "")
    if len(key) < 32:
        pytest.fail("KORA_P04_GATEWAY_KEY doit contenir la clé synthétique de la Gateway isolée")
    settings = get_settings()
    monkeypatch.setattr(settings, "ai_reading_enabled", True)
    monkeypatch.setattr(settings, "ai_gateway_url", _LOCAL_GATEWAY)
    monkeypatch.setattr(settings, "ai_gateway_key", SecretStr(key))


def test_p04_facture_scan_kora_gateway_sans_ecriture(
    client: TestClient,
    make_company: Callable[..., CompanyFixture],
    mailbox: Mailbox,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ledger = Ledger(client, make_company())
    other = Ledger(client, make_company())
    entry = ledger.create([("571", 1_475_000, 0), ("701", 0, 1_475_000)])
    assert entry.status_code == 201, entry.text
    entry_id = entry.json()["id"]
    entry_url = f"{ledger.base}/entries/{entry_id}"
    headers = ledger.company.headers
    before = client.get(entry_url, headers=headers)
    assert before.status_code == 200
    assert before.json()["status"] == "DRAFT"

    scan = _facture_scan()

    def upload() -> tuple[int, str]:
        response = client.post(
            f"{entry_url}/attachments",
            params={"filename": "facture-recette-p04.png"},
            content=scan,
            headers={**headers, "Content-Type": "image/png"},
        )
        return response.status_code, str(response.json()["id"])

    created, attachment_id = upload()
    assert created == 201
    assert upload() == (200, attachment_id)
    reading_url = f"{ledger.base}/attachments/{attachment_id}/reading"
    disabled = client.post(reading_url, headers=headers)
    assert disabled.status_code == 503
    assert client.get(reading_url, headers=headers).status_code == 404

    _configurer_gateway(monkeypatch)
    pending = client.post(reading_url, headers=headers)
    assert pending.status_code == 202
    assert pending.json()["status"] == "pending"
    mailbox.deliver()

    response = client.get(reading_url, headers=headers)
    assert response.status_code == 200, response.text
    reading = response.json()
    assert reading["status"] == "succeeded", reading
    assert reading["pages"] == 1
    assert 0 < reading["confidence_pct"] <= 100
    assert "Kora" in reading["text"]
    assert reading["suggestions"] == {
        "dates": ["2026-12-05"],
        "amounts": ["1475000"],
        # « Facture » seule ne dit pas achat ou vente : aucun compte suggéré.
        "accounts": [],
    }
    assert (
        client.get(
            f"{other.base}/attachments/{attachment_id}/reading", headers=other.company.headers
        ).status_code
        == 404
    )

    # Une lecture réussie reste disponible lors d'une indisponibilité ultérieure.
    monkeypatch.setattr(get_settings(), "ai_gateway_url", "http://127.0.0.1:1")
    repeated = client.post(reading_url, headers=headers)
    assert repeated.status_code == 200
    mailbox.deliver()
    assert client.get(reading_url, headers=headers).json() == reading
    assert client.get(entry_url, headers=headers).json() == before.json()
