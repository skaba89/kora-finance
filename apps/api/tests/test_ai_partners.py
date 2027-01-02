"""Assistant IA 7I — fiche tiers depuis un texte collé.

Base PostgreSQL (RLS forcée), Redis et worker Dramatiq réels ; le moteur IA est
remplacé par un double (aucun appel sortant).

Règles vérifiées : désactivée par défaut (serveur et module du dossier), moteur non prêt
enregistré sans appel, l'IA ne reçoit que le texte collé (aucun tiers du dossier ni
identifiant interne), valeurs contrôlées, doublons possibles signalés, aucune fiche
créée, audit sans le texte, historique propre à chaque personne et à chaque dossier,
RLS, plafonds communs avec 7B–7H."""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.orm import Session

from kora.ai import claude, partner_drafting
from kora.core.config import get_settings
from kora.db.tenant import bind_tenant
from kora.models.identity import CompanyMembership, User
from kora.tenancy.module_admin import bind_module_client
from kora.tenancy.module_config import set_module_override
from kora.tenancy.modules import Module
from kora.tenancy.roles import Role
from tests.conftest import CompanyFixture, Mailbox, UserFixture

MakeCompany = Callable[..., CompanyFixture]
MakeUser = Callable[..., UserFixture]
KEY = "kora-test-cle-claude-" + "t" * 32
TEXTE = (
    "Mamadou Bah, Directeur commercial — Société Guinéenne de Négoce SARL — "
    "Quartier Almamya, Kaloum, Conakry — Tél. +224 622 12 34 56 — m.bah@sgn-guinee.com — "
    "NIF 123456789 2Z — notre fournisseur de ciment"
)
NOMINAL: dict[str, Any] = {
    "answerable": True,
    "name": "Société Guinéenne de Négoce SARL",
    "kind": "FOURNISSEUR",
    "contact_name": "Mamadou Bah",
    "phone": "+224 622 12 34 56",
    "email": "m.bah@sgn-guinee.com",
    "address": "Quartier Almamya, Kaloum, Conakry",
    "tax_id": "123456789 2Z",
    "rccm": None,
    "understood_as": "Fournisseur de ciment à Conakry.",
}


class _FakeEngine:
    def __init__(self) -> None:
        self.prompts: list[str] = []
        self.fields: dict[str, Any] = {}
        self.failure: str | None = None

    def structured(self, **kwargs: Any) -> claude.Structured[Any]:
        self.prompts.append(kwargs["user"])
        assert kwargs["schema"] is partner_drafting.PartnerDraft
        assert kwargs["system"] == partner_drafting.SYSTEM
        if self.failure:
            raise claude.ClaudeError(self.failure)
        return claude.Structured(
            value=partner_drafting.PartnerDraft(**{**NOMINAL, **self.fields}),
            model="claude-opus-5-5",
            input_tokens=500,
            output_tokens=80,
        )


@pytest.fixture
def ia(monkeypatch: pytest.MonkeyPatch) -> _FakeEngine:
    fake = _FakeEngine()
    monkeypatch.setattr(claude, "structured", fake.structured)
    return fake


@pytest.fixture
def activee(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "ai_claude_enabled", True)
    monkeypatch.setattr(settings, "anthropic_api_key", SecretStr(KEY))


@pytest.fixture
def module_ia(db: Session, make_user: MakeUser) -> Callable[[CompanyFixture], None]:
    admin = make_user()
    db.get_one(User, admin.id).is_platform_admin = True
    db.commit()

    def _set(company: CompanyFixture) -> None:
        bind_tenant(db, None)
        bind_module_client(db, admin.id, company.id)
        set_module_override(
            db, company.id, actor_id=admin.id, module=Module.AI, enabled=True, expected_revision=0
        )
        db.commit()

    return _set


@pytest.fixture
def company(
    make_company: MakeCompany, module_ia: Callable[[CompanyFixture], None]
) -> CompanyFixture:
    created = make_company()
    module_ia(created)
    return created


def _base(company: CompanyFixture) -> str:
    return f"/api/v1/companies/{company.id}"


def _ask(
    client: TestClient,
    company: CompanyFixture,
    texte: str = TEXTE,
    headers: dict[str, str] | None = None,
) -> Any:
    return client.post(
        f"{_base(company)}/ai/partner-drafts",
        headers=headers or company.headers,
        json={"text": texte},
    )


def _run(
    client: TestClient, company: CompanyFixture, mailbox: Mailbox, texte: str = TEXTE
) -> dict[str, Any]:
    asked = _ask(client, company, texte)
    assert asked.status_code == 202, asked.text
    assert asked.json()["status"] == "pending"
    mailbox.deliver()
    read = client.get(
        f"{_base(company)}/ai/partner-drafts/{asked.json()['id']}", headers=company.headers
    )
    assert read.status_code == 200, read.text
    return dict(read.json())


def _partner(client: TestClient, company: CompanyFixture, **fields: Any) -> dict[str, Any]:
    created = client.post(
        f"{_base(company)}/partners",
        headers=company.headers,
        json={"is_client": True, **fields},
    )
    assert created.status_code == 201, created.text
    return dict(created.json())


def _count(db: Session, company: uuid.UUID, table: str) -> int:
    bind_tenant(db, company)
    query = {
        "partners": "SELECT count(*) FROM partners WHERE tenant_id = :t",
        "ai_partner_drafts": "SELECT count(*) FROM ai_partner_drafts WHERE tenant_id = :t",
    }[table]
    value = int(db.execute(text(query), {"t": company}).scalar_one())
    db.rollback()
    return value


def test_desactivee_par_defaut(
    client: TestClient, company: CompanyFixture, ia: _FakeEngine
) -> None:
    assert _ask(client, company).status_code == 503
    assert ia.prompts == []


def test_module_du_dossier_requis(
    client: TestClient, make_company: MakeCompany, ia: _FakeEngine, activee: None
) -> None:
    assert _ask(client, make_company()).status_code == 403
    assert ia.prompts == []


@pytest.mark.usefixtures("activee")
def test_moteur_non_pret_enregistre_sans_appel(
    client: TestClient,
    company: CompanyFixture,
    ia: _FakeEngine,
    mailbox: Mailbox,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with mailbox.retenue():
        asked = _ask(client, company)
        assert asked.status_code == 202
        # Clé retirée entre la demande et l'exécution : le worker n'appelle rien.
        monkeypatch.setattr(get_settings(), "anthropic_api_key", None)
    mailbox.deliver()
    data = client.get(
        f"{_base(company)}/ai/partner-drafts/{asked.json()['id']}", headers=company.headers
    ).json()
    assert (data["status"], data["error_code"], data["result"]) == ("failed", "disabled", None)
    assert ia.prompts == []


@pytest.mark.usefixtures("activee")
def test_cas_nominal_pre_remplit_sans_creer_de_fiche(
    client: TestClient, company: CompanyFixture, ia: _FakeEngine, mailbox: Mailbox, db: Session
) -> None:
    existing = _partner(client, company, name="Boulangerie de Kaloum", phone="+224 666 00 11 22")
    company_id = uuid.UUID(str(company.id))
    before = _count(db, company_id, "partners")
    data = _run(client, company, mailbox)
    assert data["status"] == "succeeded", data
    result = data["result"]
    assert result["name"] == "Société Guinéenne de Négoce SARL"
    assert (result["is_client"], result["is_supplier"]) == (False, True)
    assert result["phone"] == "+224 622 12 34 56"
    assert result["email"] == "m.bah@sgn-guinee.com"
    assert result["tax_id"] == "123456789 2Z"
    assert result["rccm"] is None
    assert result["checks"] == []
    assert result["duplicates"] == []
    assert data["model"] == "claude-opus-5-5"
    assert _count(db, company_id, "partners") == before

    # L'IA ne reçoit que le texte collé : aucun tiers du dossier, aucun identifiant.
    (prompt,) = ia.prompts
    assert f"<texte>\n{TEXTE}\n</texte>" in prompt
    for secret in ("Boulangerie", "666 00 11 22", existing["id"], str(company_id)):
        assert secret not in prompt

    # La fiche proposée passe telle quelle par la création habituelle (clic de la personne).
    created = client.post(
        f"{_base(company)}/partners",
        headers=company.headers,
        json={
            key: result[key]
            for key in ("name", "is_client", "is_supplier", "phone", "email", "address", "tax_id")
        },
    )
    assert created.status_code == 201, created.text


@pytest.mark.usefixtures("activee")
def test_doublons_possibles_signales(
    client: TestClient, company: CompanyFixture, ia: _FakeEngine, mailbox: Mailbox
) -> None:
    same_name = _partner(client, company, name="SOCIETE GUINEENNE DE NEGOCE SARL")
    same_phone = _partner(client, company, name="SGN Kaloum", phone="622 12 34 56")
    _partner(client, company, name="Autre tiers", email="contact@autre.gn")
    inactive = _partner(client, company, name="Ancien SGN", email="m.bah@sgn-guinee.com")
    client.patch(
        f"{_base(company)}/partners/{inactive['id']}",
        headers=company.headers,
        json={"is_active": False},
    )
    result = _run(client, company, mailbox)["result"]
    assert result["checks"] == ["doublon_possible"]
    assert {d["id"] for d in result["duplicates"]} == {same_name["id"], same_phone["id"]}


@pytest.mark.usefixtures("activee")
def test_valeur_absente_du_texte_non_reprise(
    client: TestClient, company: CompanyFixture, ia: _FakeEngine, mailbox: Mailbox
) -> None:
    ia.fields = {"email": "direction@sgn-guinee.com", "kind": None}
    result = _run(client, company, mailbox)["result"]
    assert result["email"] is None
    assert result["checks"] == ["type_a_choisir", "email_non_repris"]


@pytest.mark.usefixtures("activee")
def test_texte_hors_champ_enregistre_en_echec(
    client: TestClient, company: CompanyFixture, ia: _FakeEngine, mailbox: Mailbox
) -> None:
    ia.fields = {"answerable": False}
    data = _run(client, company, mailbox, "La réunion de demain est reportée.")
    assert (data["status"], data["error_code"], data["result"]) == ("failed", "out_of_scope", None)


@pytest.mark.usefixtures("activee")
def test_echec_du_moteur_enregistre(
    client: TestClient, company: CompanyFixture, ia: _FakeEngine, mailbox: Mailbox
) -> None:
    ia.failure = "unavailable"
    data = _run(client, company, mailbox)
    assert (data["status"], data["error_code"], data["result"]) == ("failed", "unavailable", None)


@pytest.mark.usefixtures("activee")
def test_audit_sans_le_texte(
    client: TestClient, company: CompanyFixture, ia: _FakeEngine, db: Session
) -> None:
    assert _ask(client, company).status_code == 202
    company_id = uuid.UUID(str(company.id))
    bind_tenant(db, company_id)
    events = (
        db.execute(
            text(
                "SELECT payload FROM audit_events WHERE tenant_id = :t "
                "AND action = 'ai_partner_draft.requested'"
            ),
            {"t": company_id},
        )
        .scalars()
        .all()
    )
    assert events == [{"longueur": len(TEXTE)}]
    db.rollback()


@pytest.mark.usefixtures("activee")
def test_texte_vide_ou_trop_long(
    client: TestClient, company: CompanyFixture, ia: _FakeEngine
) -> None:
    assert _ask(client, company, "   ").status_code == 422
    assert _ask(client, company, "x" * 1001).status_code == 422
    assert ia.prompts == []


@pytest.mark.usefixtures("activee")
def test_lecteur_sans_droit_sur_les_tiers(
    client: TestClient, company: CompanyFixture, ia: _FakeEngine, make_user: MakeUser, db: Session
) -> None:
    reader = make_user()
    db.add(CompanyMembership(company_id=company.id, user_id=reader.id, role=Role.PME_LECTEUR))
    db.commit()
    assert _ask(client, company, headers=reader.headers(client)).status_code == 403
    assert ia.prompts == []


@pytest.mark.usefixtures("activee", "ia")
def test_historique_propre_a_chaque_personne(
    client: TestClient,
    company: CompanyFixture,
    mailbox: Mailbox,
    make_user: MakeUser,
    db: Session,
) -> None:
    data = _run(client, company, mailbox)
    url = f"{_base(company)}/ai/partner-drafts"
    assert [d["id"] for d in client.get(url, headers=company.headers).json()] == [data["id"]]

    other = make_user()
    db.add(CompanyMembership(company_id=company.id, user_id=other.id, role=Role.PME_COMPTABLE))
    db.commit()
    colleague = other.headers(client)
    assert client.get(url, headers=colleague).json() == []
    assert client.get(f"{url}/{data['id']}", headers=colleague).status_code == 404


@pytest.mark.usefixtures("activee")
def test_demande_d_un_autre_dossier_introuvable(
    client: TestClient,
    company: CompanyFixture,
    ia: _FakeEngine,
    mailbox: Mailbox,
    make_company: MakeCompany,
) -> None:
    data = _run(client, company, mailbox)
    other = make_company(owner=company.owner)
    response = client.get(
        f"/api/v1/companies/{other.id}/ai/partner-drafts/{data['id']}", headers=other.headers
    )
    assert response.status_code == 404
    listed = client.get(f"/api/v1/companies/{other.id}/ai/partner-drafts", headers=other.headers)
    assert listed.json() == []


@pytest.mark.usefixtures("activee")
def test_rls_isole_les_demandes(
    client: TestClient,
    company: CompanyFixture,
    ia: _FakeEngine,
    make_company: MakeCompany,
    db: Session,
) -> None:
    assert _ask(client, company).status_code == 202
    company_id = uuid.UUID(str(company.id))
    other = uuid.UUID(str(make_company().id))
    assert _count(db, company_id, "ai_partner_drafts") == 1
    bind_tenant(db, other)
    assert db.execute(text("SELECT count(*) FROM ai_partner_drafts")).scalar_one() == 0
    db.rollback()
    bind_tenant(db, None)
    assert db.execute(text("SELECT count(*) FROM ai_partner_drafts")).scalar_one() == 0
    db.rollback()


@pytest.mark.usefixtures("activee")
def test_plafond_commun(
    client: TestClient, company: CompanyFixture, ia: _FakeEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "ai_claude_requests_per_company_day", 1)
    assert _ask(client, company).status_code == 202
    refused = _ask(client, company)
    assert refused.status_code == 429
    assert refused.headers["Retry-After"]
