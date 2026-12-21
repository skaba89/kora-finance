"""Assistant IA 7A — lecture assistée des pièces : parcours complet sur la vraie pile.

Base PostgreSQL (RLS forcée), stockage Garage et worker Dramatiq réels ; seule la
passerelle IA DSIG est remplacée par un double (aucun appel réseau sortant en test).

Règle de la phase 7 vérifiée ici : la lecture ne crée ni ne modifie aucune écriture.
"""

import os
import uuid
from collections.abc import Callable
from typing import Any

import pytest
from dramatiq.brokers.stub import StubBroker
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.orm import Session

from kora.ai import gateway
from kora.core.config import get_settings
from kora.db.tenant import bind_tenant
from kora.worker.broker import broker
from tests.conftest import CompanyFixture, Mailbox
from tests.ledger_helpers import Ledger

MakeCompany = Callable[..., CompanyFixture]

SALE = [("571", 1_475_000, 0), ("701", 0, 1_475_000)]
PDF = b"%PDF-1.7\n" + os.urandom(2048) + b"\n%%EOF\n"
KEY = "kora-test-cle-passerelle-" + "k" * 32
OCR_TEXT = "Facture du 05/12/2026\nNet à payer : 1 475 000 GNF"


class _FakeGateway:
    def __init__(self) -> None:
        self.calls: list[tuple[str, bytes, str]] = []
        self.failure: str | None = None
        self.text = OCR_TEXT

    def extract(
        self, base_url: str, key: str, timeout: float, content: bytes, content_type: str
    ) -> gateway.Extraction:
        assert key == KEY
        self.calls.append((base_url, content, content_type))
        if self.failure:
            raise gateway.GatewayError(self.failure)
        return gateway.Extraction(text=self.text, pages=1, confidence_pct=88, method="tesseract")


@pytest.fixture
def passerelle(monkeypatch: pytest.MonkeyPatch) -> _FakeGateway:
    fake = _FakeGateway()
    monkeypatch.setattr(gateway, "extract", fake.extract)
    return fake


@pytest.fixture
def activee(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "ai_reading_enabled", True)
    monkeypatch.setattr(settings, "ai_gateway_url", "http://passerelle.test")
    monkeypatch.setattr(settings, "ai_gateway_key", SecretStr(KEY))


@pytest.fixture
def ledger(client: TestClient, make_company: MakeCompany) -> Ledger:
    return Ledger(client, make_company())


def _piece(ledger: Ledger) -> tuple[str, str]:
    created = ledger.create(SALE)
    assert created.status_code == 201, created.text
    entry_id = str(created.json()["id"])
    uploaded = ledger.client.post(
        f"{ledger.base}/entries/{entry_id}/attachments",
        params={"filename": "facture-client-confidentielle.pdf"},
        content=PDF,
        headers={**ledger.company.headers, "Content-Type": "application/pdf"},
    )
    assert uploaded.status_code == 201, uploaded.text
    return entry_id, str(uploaded.json()["id"])


def _demander(ledger: Ledger, attachment_id: str) -> Any:
    return ledger.client.post(
        f"{ledger.base}/attachments/{attachment_id}/reading", headers=ledger.company.headers
    )


def _lire(ledger: Ledger, attachment_id: str) -> Any:
    return ledger.client.get(
        f"{ledger.base}/attachments/{attachment_id}/reading", headers=ledger.company.headers
    )


def _taches() -> list[str]:
    assert isinstance(broker, StubBroker)
    return [m.decode() for m in broker.queues["default"].queue]


def test_desactivee_par_defaut_aucun_appel_ni_tache(
    ledger: Ledger, passerelle: _FakeGateway
) -> None:
    _, attachment_id = _piece(ledger)
    response = _demander(ledger, attachment_id)
    assert response.status_code == 503
    assert "pas activée" in response.json()["detail"]
    assert not any("read_attachment" in t for t in _taches())
    assert passerelle.calls == []
    assert _lire(ledger, attachment_id).status_code == 404


@pytest.mark.usefixtures("activee")
def test_lecture_complete_texte_et_suggestions(
    ledger: Ledger, passerelle: _FakeGateway, mailbox: Mailbox
) -> None:
    _, attachment_id = _piece(ledger)

    requested = _demander(ledger, attachment_id)
    assert requested.status_code == 202, requested.text
    assert requested.json()["status"] == "pending"
    mailbox.deliver()  # exécute la tâche dans le worker réel

    reading = _lire(ledger, attachment_id).json()
    assert reading["status"] == "succeeded"
    assert reading["text"] == OCR_TEXT
    assert reading["confidence_pct"] == 88
    assert reading["suggestions"] == {
        "dates": ["2026-12-05"],
        "amounts": ["1475000"],
        # « Facture » seule ne dit pas achat ou vente : aucun compte suggéré.
        "accounts": [],
    }
    assert reading["error_code"] is None
    assert reading["completed_at"] is not None
    # La passerelle a reçu le contenu déchiffré exact, avec son type réel.
    assert passerelle.calls == [("http://passerelle.test", PDF, "application/pdf")]


@pytest.mark.usefixtures("activee")
def test_redemander_une_lecture_reussie_ne_rappelle_pas_la_passerelle(
    ledger: Ledger, passerelle: _FakeGateway, mailbox: Mailbox
) -> None:
    _, attachment_id = _piece(ledger)
    _demander(ledger, attachment_id)
    mailbox.deliver()

    again = _demander(ledger, attachment_id)
    assert again.status_code == 200
    assert again.json()["status"] == "succeeded"
    mailbox.deliver()
    assert len(passerelle.calls) == 1


@pytest.mark.usefixtures("activee")
def test_echec_enregistre_avec_son_code_puis_relance(
    ledger: Ledger, passerelle: _FakeGateway, mailbox: Mailbox
) -> None:
    _, attachment_id = _piece(ledger)
    passerelle.failure = "busy"
    _demander(ledger, attachment_id)
    mailbox.deliver()
    failed = _lire(ledger, attachment_id).json()
    assert failed["status"] == "failed"
    assert failed["error_code"] == "busy"
    assert failed["suggestions"] is None

    passerelle.failure = None
    retried = _demander(ledger, attachment_id)
    assert retried.status_code == 202
    assert retried.json()["status"] == "pending"
    mailbox.deliver()
    assert _lire(ledger, attachment_id).json()["status"] == "succeeded"
    assert len(passerelle.calls) == 2


@pytest.mark.usefixtures("activee")
def test_texte_borne_mais_suggestions_sur_le_texte_complet(
    ledger: Ledger, passerelle: _FakeGateway, mailbox: Mailbox, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "ai_reading_max_chars", 1000)
    passerelle.text = "x" * 2000 + "\nTotal 2 000 000 GNF"
    _, attachment_id = _piece(ledger)
    _demander(ledger, attachment_id)
    mailbox.deliver()
    reading = _lire(ledger, attachment_id).json()
    assert len(reading["text"]) == 1000
    assert reading["text_truncated"] is True
    assert reading["suggestions"]["amounts"] == ["2000000"]


@pytest.mark.usefixtures("activee")
def test_aucune_ecriture_creee_ni_modifiee_par_la_lecture(
    ledger: Ledger, passerelle: _FakeGateway, mailbox: Mailbox, db: Session
) -> None:
    entry_id, attachment_id = _piece(ledger)
    url = f"{ledger.base}/entries/{entry_id}"
    before_entry = ledger.client.get(url, headers=ledger.company.headers).json()
    company = uuid.UUID(str(ledger.company.id))

    def compter() -> tuple[int, int]:
        # Rôle applicatif soumis à la RLS : le dossier est lié explicitement.
        bind_tenant(db, company)
        entries = db.execute(
            text("SELECT count(*) FROM journal_entries WHERE tenant_id = :t"), {"t": company}
        ).scalar_one()
        lines = db.execute(
            text("SELECT count(*) FROM journal_lines WHERE tenant_id = :t"), {"t": company}
        ).scalar_one()
        db.rollback()
        return entries, lines

    before = compter()
    _demander(ledger, attachment_id)
    mailbox.deliver()
    assert _lire(ledger, attachment_id).json()["status"] == "succeeded"

    assert compter() == before
    assert ledger.client.get(url, headers=ledger.company.headers).json() == before_entry


@pytest.mark.usefixtures("activee")
def test_piece_d_un_autre_dossier_introuvable(
    client: TestClient, make_company: MakeCompany, passerelle: _FakeGateway
) -> None:
    mine, theirs = Ledger(client, make_company()), Ledger(client, make_company())
    _, their_attachment = _piece(theirs)
    for method in ("POST", "GET"):
        response = client.request(
            method,
            f"{mine.base}/attachments/{their_attachment}/reading",
            headers=mine.company.headers,
        )
        assert response.status_code == 404, (method, response.text)
    assert passerelle.calls == []


@pytest.mark.usefixtures("activee")
def test_demande_tracee_dans_l_audit(ledger: Ledger, passerelle: _FakeGateway) -> None:
    _, attachment_id = _piece(ledger)
    _demander(ledger, attachment_id)
    events = ledger.client.get(f"{ledger.base}/audit-events", headers=ledger.company.headers).json()
    assert any(e["action"] == "attachment.reading_requested" for e in events["items"])
