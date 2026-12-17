"""Assistant IA 7F — déclenchements automatiques (pièce déposée, relevé importé).

Base PostgreSQL (RLS forcée), Redis, stockage Garage et worker Dramatiq réels ; la
passerelle DSIG et l'API Claude sont remplacées par des doubles (aucun appel sortant).

Règles vérifiées : tout est désactivé par défaut ; activer exige le droit de modifier
le dossier et le module « Assistant IA » ; chaque changement est audité ; un
déclenchement fait la même demande qu'un clic (mêmes contrôles et plafonds) et laisse
une trace d'audit propre ; il n'empêche jamais le dépôt ou l'import d'aboutir ; rien
n'est validé ni appliqué en comptabilité.
"""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.orm import Session

from kora.ai import automation, categorizing, claude, drafting, gateway
from kora.core.config import get_settings
from kora.db.tenant import bind_tenant
from kora.models.identity import CompanyMembership, User
from kora.tenancy.module_admin import bind_module_client
from kora.tenancy.module_config import set_module_override
from kora.tenancy.modules import Module
from kora.tenancy.roles import Role
from tests.conftest import CompanyFixture, Mailbox, UserFixture
from tests.ledger_helpers import Ledger
from tests.test_ai_propositions import DRAFT, OCR_TEXT, PDF, _extraction
from tests.test_treasury_statements import OFX, Statements, _banque_id

MakeCompany = Callable[..., CompanyFixture]
MakeUser = Callable[..., UserFixture]
SetModule = Callable[[CompanyFixture, bool], None]
OFF = dict.fromkeys(automation.TRIGGERS, False)
GATEWAY_KEY = "kora-test-cle-passerelle-" + "a" * 32
CLAUDE_KEY = "kora-test-cle-claude-" + "a" * 32


class _FakeClaude:
    def __init__(self) -> None:
        self.schemas: list[type[Any]] = []

    def structured(self, **kwargs: Any) -> claude.Structured[Any]:
        schema = kwargs["schema"]
        self.schemas.append(schema)
        value: Any
        if schema is drafting.PieceExtraction:
            value = _extraction()
        else:
            assert schema is categorizing.StatementCategories
            value = categorizing.StatementCategories(lines=[])
        return claude.Structured(
            value=value, model="claude-opus-5-5", input_tokens=1000, output_tokens=200
        )


@pytest.fixture
def ia(monkeypatch: pytest.MonkeyPatch) -> _FakeClaude:
    fake = _FakeClaude()
    monkeypatch.setattr(claude, "structured", fake.structured)
    monkeypatch.setattr(
        gateway,
        "extract",
        lambda *args: gateway.Extraction(
            text=OCR_TEXT, pages=1, confidence_pct=91, method="tesseract"
        ),
    )
    return fake


@pytest.fixture
def services(monkeypatch: pytest.MonkeyPatch) -> None:
    """Lecture DSIG et IA générative activées sur le service (comme en recette)."""
    settings = get_settings()
    monkeypatch.setattr(settings, "ai_reading_enabled", True)
    monkeypatch.setattr(settings, "ai_gateway_url", "http://passerelle.test")
    monkeypatch.setattr(settings, "ai_gateway_key", SecretStr(GATEWAY_KEY))
    monkeypatch.setattr(settings, "ai_claude_enabled", True)
    monkeypatch.setattr(settings, "anthropic_api_key", SecretStr(CLAUDE_KEY))


@pytest.fixture
def module_ia(db: Session, make_user: MakeUser) -> SetModule:
    admin = make_user()
    db.get_one(User, admin.id).is_platform_admin = True
    db.commit()
    revisions: dict[uuid.UUID, int] = {}

    def _set(company: CompanyFixture, enabled: bool) -> None:
        bind_tenant(db, None)
        bind_module_client(db, admin.id, company.id)
        set_module_override(
            db,
            company.id,
            actor_id=admin.id,
            module=Module.AI,
            enabled=enabled,
            expected_revision=revisions.get(company.id, 0),
        )
        db.commit()
        revisions[company.id] = revisions.get(company.id, 0) + 1

    return _set


@pytest.fixture
def ledger(client: TestClient, make_company: MakeCompany, module_ia: SetModule) -> Ledger:
    company = make_company()
    module_ia(company, True)
    return Ledger(client, company)


def _settings(ledger: Ledger, headers: dict[str, str] | None = None) -> Any:
    return ledger.client.get(
        f"{ledger.base}/ai/automation", headers=headers or ledger.company.headers
    )


def _set(
    ledger: Ledger,
    *,
    draft: bool = False,
    categorize: bool = False,
    revision: int = 0,
    headers: dict[str, str] | None = None,
) -> Any:
    return ledger.client.put(
        f"{ledger.base}/ai/automation",
        headers=headers or ledger.company.headers,
        json={
            "draft_from_attachment": draft,
            "categorize_statements": categorize,
            "expected_revision": revision,
        },
    )


def _upload(ledger: Ledger) -> tuple[str, str, Any]:
    created = ledger.create(DRAFT)
    assert created.status_code == 201, created.text
    entry_id = str(created.json()["id"])
    uploaded = ledger.client.post(
        f"{ledger.base}/entries/{entry_id}/attachments",
        params={"filename": "facture.pdf"},
        content=PDF,
        headers={**ledger.company.headers, "Content-Type": "application/pdf"},
    )
    return entry_id, str(uploaded.json().get("id", "")), uploaded


def _reading(ledger: Ledger, attachment_id: str) -> Any:
    return ledger.client.get(
        f"{ledger.base}/attachments/{attachment_id}/reading", headers=ledger.company.headers
    )


def _proposal(ledger: Ledger, attachment_id: str) -> Any:
    return ledger.client.get(
        f"{ledger.base}/attachments/{attachment_id}/ai-proposal", headers=ledger.company.headers
    )


def _import(ledger: Ledger) -> tuple[str, Any]:
    account = _banque_id(ledger.client, ledger.company)
    imported = Statements(ledger.client, ledger.company).import_file(account, OFX)
    return str(imported.json().get("id", "")), imported


def _categorization(ledger: Ledger, statement_id: str) -> Any:
    return ledger.client.get(
        f"{ledger.base}/treasury/statements/{statement_id}/ai-categorization",
        headers=ledger.company.headers,
    )


def _audit(db: Session, ledger: Ledger, action: str) -> list[Any]:
    company = uuid.UUID(str(ledger.company.id))
    bind_tenant(db, company)
    rows = (
        db.execute(
            text(
                "SELECT payload FROM audit_events WHERE tenant_id = :t AND action = :a ORDER BY id"
            ),
            {"t": company, "a": action},
        )
        .scalars()
        .all()
    )
    db.rollback()
    return list(rows)


# --- Réglages


def test_reglages_desactives_par_defaut(ledger: Ledger) -> None:
    data = _settings(ledger).json()
    assert data["draft_from_attachment"] is False
    assert data["categorize_statements"] is False
    assert data["revision"] == 0
    assert data["availability"]["module_enabled"] is True


@pytest.mark.usefixtures("services")
def test_activation_auditee_avec_controle_de_revision(ledger: Ledger, db: Session) -> None:
    updated = _set(ledger, draft=True)
    assert updated.status_code == 200, updated.text
    assert updated.json()["draft_from_attachment"] is True
    assert updated.json()["revision"] == 1
    # Révision périmée : refus, rien n'est écrasé.
    assert _set(ledger, categorize=True, revision=0).status_code == 409
    assert _set(ledger, draft=False, categorize=True, revision=1).status_code == 200
    events = _audit(db, ledger, "ai_automation.updated")
    assert [e["apres"] for e in events] == [
        {**OFF, "draft_from_attachment": True},
        {**OFF, "categorize_statements": True},
    ]


def test_activation_reservee_a_qui_peut_modifier_le_dossier(
    ledger: Ledger, make_user: MakeUser, db: Session
) -> None:
    reader = make_user()
    db.add(
        CompanyMembership(company_id=ledger.company.id, user_id=reader.id, role=Role.PME_LECTEUR)
    )
    db.commit()
    headers = reader.headers(ledger.client)
    assert _settings(ledger, headers).status_code == 200
    assert _set(ledger, draft=True, headers=headers).status_code == 403


def test_activation_exige_le_module(client: TestClient, make_company: MakeCompany) -> None:
    ledger = Ledger(client, make_company())
    assert _set(ledger, draft=True).status_code == 403
    # Tout désactiver reste possible sans le module.
    assert _set(ledger).status_code == 200


# --- Pièce déposée → lecture → proposition


@pytest.mark.usefixtures("services")
def test_rien_n_est_declenche_sans_reglage(
    ledger: Ledger, ia: _FakeClaude, mailbox: Mailbox
) -> None:
    _, attachment_id, uploaded = _upload(ledger)
    assert uploaded.status_code == 201
    mailbox.deliver()
    assert _reading(ledger, attachment_id).status_code == 404
    assert ia.schemas == []


@pytest.mark.usefixtures("services")
def test_piece_deposee_lue_puis_proposee(
    ledger: Ledger, ia: _FakeClaude, mailbox: Mailbox, db: Session
) -> None:
    assert _set(ledger, draft=True).status_code == 200
    entry_id, attachment_id, uploaded = _upload(ledger)
    assert uploaded.status_code == 201, uploaded.text
    mailbox.deliver()
    assert _reading(ledger, attachment_id).json()["status"] == "succeeded"
    mailbox.deliver()
    proposal = _proposal(ledger, attachment_id)
    assert proposal.status_code == 200, proposal.text
    assert proposal.json()["status"] == "succeeded"
    assert ia.schemas == [drafting.PieceExtraction]
    # Proposition seulement : le brouillon de la pièce n'est pas touché.
    entry = ledger.client.get(f"{ledger.base}/entries/{entry_id}", headers=ledger.company.headers)
    assert entry.json()["status"] == "DRAFT"
    assert [e["etape"] for e in _audit(db, ledger, "ai_automation.triggered")] == [
        "lecture",
        "proposition",
    ]


@pytest.mark.usefixtures("services")
def test_ia_generative_coupee_lecture_seule(
    ledger: Ledger, ia: _FakeClaude, mailbox: Mailbox, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert _set(ledger, draft=True).status_code == 200
    monkeypatch.setattr(get_settings(), "ai_claude_enabled", False)
    _, attachment_id, _ = _upload(ledger)
    mailbox.deliver()
    mailbox.deliver()
    assert _reading(ledger, attachment_id).json()["status"] == "succeeded"
    assert _proposal(ledger, attachment_id).status_code == 404
    assert ia.schemas == []


@pytest.mark.usefixtures("services")
def test_lecture_coupee_le_depot_aboutit(
    ledger: Ledger, ia: _FakeClaude, mailbox: Mailbox, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert _set(ledger, draft=True).status_code == 200
    monkeypatch.setattr(get_settings(), "ai_reading_enabled", False)
    _, attachment_id, uploaded = _upload(ledger)
    assert uploaded.status_code == 201
    mailbox.deliver()
    assert _reading(ledger, attachment_id).status_code == 404


@pytest.mark.usefixtures("services")
def test_module_retire_apres_activation(
    ledger: Ledger, ia: _FakeClaude, mailbox: Mailbox, module_ia: SetModule
) -> None:
    assert _set(ledger, draft=True).status_code == 200
    module_ia(ledger.company, False)
    _, attachment_id, uploaded = _upload(ledger)
    assert uploaded.status_code == 201
    mailbox.deliver()
    assert _reading(ledger, attachment_id).status_code == 404


# --- Relevé importé → catégorisation


@pytest.mark.usefixtures("services")
def test_releve_importe_categorise(
    ledger: Ledger, ia: _FakeClaude, mailbox: Mailbox, db: Session
) -> None:
    assert _set(ledger, categorize=True).status_code == 200
    statement_id, imported = _import(ledger)
    assert imported.status_code == 201, imported.text
    mailbox.deliver()
    assert _categorization(ledger, statement_id).status_code == 200
    assert ia.schemas == [categorizing.StatementCategories]
    events = _audit(db, ledger, "ai_automation.triggered")
    assert events == [
        {"declencheur": "categorize_statements", "etape": "categorisation", "cible": statement_id}
    ]


@pytest.mark.usefixtures("services")
def test_plafond_atteint_l_import_aboutit(
    ledger: Ledger, ia: _FakeClaude, mailbox: Mailbox, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert _set(ledger, categorize=True).status_code == 200
    monkeypatch.setattr(get_settings(), "ai_claude_requests_per_company_day", 0)
    statement_id, imported = _import(ledger)
    assert imported.status_code == 201, imported.text
    mailbox.deliver()
    assert _categorization(ledger, statement_id).status_code == 404
    assert ia.schemas == []


@pytest.mark.usefixtures("services")
def test_releve_sans_reglage_non_categorise(
    ledger: Ledger, ia: _FakeClaude, mailbox: Mailbox
) -> None:
    statement_id, imported = _import(ledger)
    assert imported.status_code == 201
    mailbox.deliver()
    assert _categorization(ledger, statement_id).status_code == 404
    assert ia.schemas == []
