"""Assistant IA 7H — facture ou devis depuis une phrase.

Base PostgreSQL (RLS forcée), Redis et worker Dramatiq réels ; le moteur IA est
remplacé par un double qui répond selon les listes numérotées reçues (aucun appel
sortant).

Règles vérifiées : désactivée par défaut (serveur et module du dossier), l'IA ne reçoit
ni montant du dossier ni identifiant interne, valeurs contrôlées (quantité et prix lus
dans la phrase, client nommé, numéro hors liste jamais suivi, phrase hors champ
refusée), aucun document créé avant le clic, « Créer le brouillon » idempotent et
toujours en brouillon (jamais émis ni numéroté), proposition incomplète renvoyée au
formulaire, historique propre à chaque personne et à chaque dossier, RLS, droits."""

import re
import uuid
from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.orm import Session

from kora.ai import claude, sales_drafting
from kora.core.config import get_settings
from kora.db.tenant import bind_tenant
from kora.models.identity import CompanyMembership, User
from kora.tenancy.module_admin import bind_module_client
from kora.tenancy.module_config import set_module_override
from kora.tenancy.modules import Module
from kora.tenancy.roles import Role
from tests.conftest import CompanyFixture, Mailbox, UserFixture
from tests.exercice_glissant import DEBUT, EXERCICE

MakeCompany = Callable[..., CompanyFixture]
MakeUser = Callable[..., UserFixture]
KEY = "kora-test-cle-claude-" + "h" * 32
CLIENT = "Boutique Diallo"
PHRASE = f"Facture à {CLIENT} : 3 sacs de riz à 450 000 GNF avec TVA"


def _number(prompt: str, needle: str) -> int:
    """Numéro, dans la liste reçue par l'IA, de la première ligne contenant `needle`."""
    for line in prompt.splitlines():
        match = re.match(r"(\d+)\. (.*)", line)
        if match and needle in match[2]:
            return int(match[1])
    raise AssertionError(f"{needle} absent des listes")


class _FakeEngine:
    def __init__(self) -> None:
        self.prompts: list[str] = []
        self.fields: Callable[[str], dict[str, Any]] = self.nominal
        self.failure: str | None = None

    @staticmethod
    def nominal(prompt: str) -> dict[str, Any]:
        return {
            "client": _number(prompt, CLIENT),
            "lines": [
                {
                    "label": "Sacs de riz",
                    "quantity": "3",
                    "unit_price": "450 000",
                    "tax": _number(prompt, "TVA test"),
                }
            ],
        }

    def structured(self, **kwargs: Any) -> claude.Structured[Any]:
        self.prompts.append(kwargs["user"])
        assert kwargs["schema"] is sales_drafting.SalesDraft
        assert kwargs["system"] == sales_drafting.SYSTEM
        if self.failure:
            raise claude.ClaudeError(self.failure)
        value: dict[str, Any] = {
            "answerable": True,
            "doc_kind": "invoice",
            "client": None,
            "lines": [],
            "due_date": None,
            "understood_as": "Facture de riz.",
        }
        value.update(self.fields(kwargs["user"]))
        return claude.Structured(
            value=sales_drafting.SalesDraft(**value),
            model="claude-opus-5-5",
            input_tokens=700,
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


class Dossier:
    def __init__(self, client: TestClient, company: CompanyFixture) -> None:
        self.client = client
        self.company = company
        self.base = f"/api/v1/companies/{company.id}"
        partner = client.post(
            f"{self.base}/partners",
            headers=company.headers,
            json={"name": CLIENT, "is_client": True, "address": "Kaloum, Conakry"},
        )
        assert partner.status_code == 201, partner.text
        self.partner_id: str = partner.json()["id"]
        rate = client.post(
            f"{self.base}/tax-rates",
            headers=company.headers,
            json={
                "code": "TVA_TEST_7H",
                "label": "TVA test",
                "kind": "TVA",
                "rate_basis_points": 1800,
                "valid_from": DEBUT,
            },
        )
        assert rate.status_code == 201, rate.text
        self.rate_id: str = rate.json()["id"]


@pytest.fixture
def dossier(
    client: TestClient, make_company: MakeCompany, module_ia: Callable[[CompanyFixture], None]
) -> Dossier:
    company = make_company(first_fiscal_year=EXERCICE)  # couvre toujours le jour présent
    module_ia(company)
    return Dossier(client, company)


def _ask(dossier: Dossier, phrase: str = PHRASE, headers: dict[str, str] | None = None) -> Any:
    return dossier.client.post(
        f"{dossier.base}/ai/sales-drafts",
        headers=headers or dossier.company.headers,
        json={"text": phrase},
    )


def _run(dossier: Dossier, mailbox: Mailbox, phrase: str = PHRASE) -> dict[str, Any]:
    asked = _ask(dossier, phrase)
    assert asked.status_code == 202, asked.text
    assert asked.json()["status"] == "pending"
    mailbox.deliver()
    read = dossier.client.get(
        f"{dossier.base}/ai/sales-drafts/{asked.json()['id']}", headers=dossier.company.headers
    )
    assert read.status_code == 200, read.text
    return dict(read.json())


def _apply(dossier: Dossier, draft_id: str, headers: dict[str, str] | None = None) -> Any:
    return dossier.client.post(
        f"{dossier.base}/ai/sales-drafts/{draft_id}/apply",
        headers=headers or dossier.company.headers,
    )


def _documents(dossier: Dossier) -> list[dict[str, Any]]:
    listed = dossier.client.get(f"{dossier.base}/sales", headers=dossier.company.headers)
    assert listed.status_code == 200, listed.text
    return list(listed.json()["items"])


def test_desactivee_par_defaut(dossier: Dossier, ia: _FakeEngine) -> None:
    assert _ask(dossier).status_code == 503
    assert ia.prompts == []


def test_module_du_dossier_requis(
    client: TestClient, make_company: MakeCompany, ia: _FakeEngine, activee: None
) -> None:
    dossier = Dossier(client, make_company())
    assert _ask(dossier).status_code == 403
    assert ia.prompts == []


@pytest.mark.usefixtures("activee")
def test_cas_nominal_puis_brouillon_cree_une_seule_fois(
    dossier: Dossier, ia: _FakeEngine, mailbox: Mailbox
) -> None:
    data = _run(dossier, mailbox)
    assert data["status"] == "succeeded", data
    result = data["result"]
    assert result["doc_kind"] == "invoice"
    assert result["partner_id"] == dossier.partner_id
    assert result["complete"] is True
    (line,) = result["lines"]
    assert (line["quantity"], line["unit_price_ht"], line["tax_rate_id"]) == (
        3000,
        "450000",
        dossier.rate_id,
    )
    assert data["applied_at"] is None
    # Aucun document avant le clic de la personne.
    assert _documents(dossier) == []

    (prompt,) = ia.prompts
    assert f"<phrase>\n{PHRASE}\n</phrase>" in prompt
    for secret in (dossier.partner_id, dossier.rate_id, str(dossier.company.id)):
        assert secret not in prompt

    first = _apply(dossier, data["id"])
    assert first.status_code == 200, first.text
    document_id = first.json()["document_id"]
    assert document_id
    assert first.json()["applied_at"]
    second = _apply(dossier, data["id"])
    assert second.status_code == 200
    assert second.json()["document_id"] == document_id

    (document,) = _documents(dossier)
    assert document["id"] == document_id
    detail = dossier.client.get(
        f"{dossier.base}/sales/{document_id}", headers=dossier.company.headers
    ).json()
    # Brouillon jamais émis ni numéroté ; montants calculés par le service des ventes.
    assert detail["status"] == "DRAFT"
    assert detail["number"] is None
    assert detail["doc_kind"] == "invoice"
    assert detail["partner_id"] == dossier.partner_id
    assert detail["total_ht"] == "1350000"


@pytest.mark.usefixtures("activee")
def test_audit_sans_la_phrase(dossier: Dossier, ia: _FakeEngine, db: Session) -> None:
    assert _ask(dossier).status_code == 202
    company = uuid.UUID(str(dossier.company.id))
    bind_tenant(db, company)
    events = (
        db.execute(
            text(
                "SELECT payload FROM audit_events WHERE tenant_id = :t "
                "AND action = 'ai_sales_draft.requested'"
            ),
            {"t": company},
        )
        .scalars()
        .all()
    )
    assert events == [{"longueur": len(PHRASE)}]
    db.rollback()


@pytest.mark.usefixtures("activee")
def test_valeur_absente_de_la_phrase_renvoie_au_formulaire(
    dossier: Dossier, ia: _FakeEngine, mailbox: Mailbox
) -> None:
    def fields(prompt: str) -> dict[str, Any]:
        value = _FakeEngine.nominal(prompt)
        value["lines"][0]["unit_price"] = "500 000"
        return value

    ia.fields = fields
    data = _run(dossier, mailbox)
    assert data["status"] == "succeeded"
    line = data["result"]["lines"][0]
    assert line["unit_price_ht"] is None
    assert line["checks"] == ["prix_non_repris"]
    assert data["result"]["complete"] is False
    refused = _apply(dossier, data["id"])
    assert refused.status_code == 409
    assert _documents(dossier) == []


@pytest.mark.usefixtures("activee")
def test_client_non_nomme_laisse_a_choisir(
    dossier: Dossier, ia: _FakeEngine, mailbox: Mailbox
) -> None:
    data = _run(dossier, mailbox, "Facture : 3 sacs de riz à 450 000 GNF avec TVA")
    assert data["status"] == "succeeded"
    assert data["result"]["partner_id"] is None
    assert data["result"]["checks"] == ["client_a_choisir"]
    assert _apply(dossier, data["id"]).status_code == 409


@pytest.mark.usefixtures("activee")
def test_numero_hors_liste_jamais_suivi(
    dossier: Dossier, ia: _FakeEngine, mailbox: Mailbox
) -> None:
    def fields(prompt: str) -> dict[str, Any]:
        value = _FakeEngine.nominal(prompt)
        value["lines"][0]["tax"] = 99
        return value

    ia.fields = fields
    data = _run(dossier, mailbox)
    line = data["result"]["lines"][0]
    assert line["tax_rate_id"] is None
    assert line["checks"] == ["compte_hors_liste", "taxe_a_choisir"]
    assert data["result"]["complete"] is False


@pytest.mark.usefixtures("activee")
def test_phrase_hors_champ_refusee(dossier: Dossier, ia: _FakeEngine, mailbox: Mailbox) -> None:
    ia.fields = lambda prompt: {"answerable": False, "understood_as": "Achat de fournitures."}
    data = _run(dossier, mailbox, "Payé le loyer du bureau")
    assert (data["status"], data["error_code"], data["result"]) == (
        "failed",
        "out_of_scope",
        None,
    )
    assert _apply(dossier, data["id"]).status_code == 409


@pytest.mark.usefixtures("activee")
def test_echec_du_moteur_enregistre(dossier: Dossier, ia: _FakeEngine, mailbox: Mailbox) -> None:
    ia.failure = "unavailable"
    data = _run(dossier, mailbox)
    assert (data["status"], data["error_code"], data["result"]) == ("failed", "unavailable", None)


@pytest.mark.usefixtures("activee")
def test_phrase_vide_ou_trop_longue(dossier: Dossier, ia: _FakeEngine) -> None:
    assert _ask(dossier, "   ").status_code == 422
    assert _ask(dossier, "x" * 501).status_code == 422
    assert ia.prompts == []


@pytest.mark.usefixtures("activee")
def test_lecteur_sans_droit_de_vente(
    dossier: Dossier, ia: _FakeEngine, make_user: MakeUser, db: Session
) -> None:
    reader = make_user()
    db.add(
        CompanyMembership(company_id=dossier.company.id, user_id=reader.id, role=Role.PME_LECTEUR)
    )
    db.commit()
    assert _ask(dossier, headers=reader.headers(dossier.client)).status_code == 403
    assert ia.prompts == []


@pytest.mark.usefixtures("activee")
def test_historique_et_creation_propres_a_chaque_personne(
    dossier: Dossier, ia: _FakeEngine, mailbox: Mailbox, make_user: MakeUser, db: Session
) -> None:
    data = _run(dossier, mailbox)
    url = f"{dossier.base}/ai/sales-drafts"
    listed = dossier.client.get(url, headers=dossier.company.headers).json()
    assert [d["id"] for d in listed] == [data["id"]]

    other = make_user()
    db.add(
        CompanyMembership(company_id=dossier.company.id, user_id=other.id, role=Role.PME_COMPTABLE)
    )
    db.commit()
    colleague = other.headers(dossier.client)
    assert dossier.client.get(url, headers=colleague).json() == []
    assert dossier.client.get(f"{url}/{data['id']}", headers=colleague).status_code == 404
    assert _apply(dossier, data["id"], headers=colleague).status_code == 404
    assert _documents(dossier) == []


@pytest.mark.usefixtures("activee")
def test_demande_d_un_autre_dossier_introuvable(
    dossier: Dossier,
    ia: _FakeEngine,
    mailbox: Mailbox,
    make_company: MakeCompany,
    client: TestClient,
) -> None:
    data = _run(dossier, mailbox)
    other = make_company(owner=dossier.company.owner)
    base = f"/api/v1/companies/{other.id}/ai/sales-drafts"
    assert client.get(f"{base}/{data['id']}", headers=other.headers).status_code == 404
    assert client.post(f"{base}/{data['id']}/apply", headers=other.headers).status_code == 404
    assert client.get(base, headers=other.headers).json() == []


@pytest.mark.usefixtures("activee")
def test_rls_isole_les_demandes(
    dossier: Dossier, ia: _FakeEngine, make_company: MakeCompany, db: Session
) -> None:
    assert _ask(dossier).status_code == 202
    company = uuid.UUID(str(dossier.company.id))
    other = uuid.UUID(str(make_company().id))
    bind_tenant(db, company)
    assert db.execute(text("SELECT count(*) FROM ai_sales_drafts")).scalar_one() == 1
    db.rollback()
    bind_tenant(db, other)
    assert db.execute(text("SELECT count(*) FROM ai_sales_drafts")).scalar_one() == 0
    db.rollback()
    bind_tenant(db, None)
    assert db.execute(text("SELECT count(*) FROM ai_sales_drafts")).scalar_one() == 0
    db.rollback()


@pytest.mark.usefixtures("activee")
def test_plafond_commun(dossier: Dossier, ia: _FakeEngine, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "ai_claude_requests_per_company_day", 1)
    assert _ask(dossier).status_code == 202
    refused = _ask(dossier)
    assert refused.status_code == 429
    assert refused.headers["Retry-After"]
