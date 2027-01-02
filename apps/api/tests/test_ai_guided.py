"""Assistant IA 7G — saisie en langage naturel.

Base PostgreSQL (RLS forcée), Redis et worker Dramatiq réels ; le moteur IA est
remplacé par un double qui répond selon les listes numérotées reçues (aucun appel
sortant).

Règles vérifiées : désactivée par défaut (serveur et module du dossier), moteur non prêt
enregistré sans appel, l'IA ne reçoit aucun montant du dossier ni identifiant interne,
paramètres contrôlés (montant lu dans la phrase, date non pré-remplie si absente,
compte hors liste et opération incohérente refusés), aucune écriture créée, historique
propre à chaque personne et à chaque dossier, RLS, plafonds communs avec 7B–7F."""

import re
import uuid
from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.orm import Session

from kora.ai import claude, guided_drafting
from kora.core.config import get_settings
from kora.db.tenant import bind_tenant
from kora.models.identity import CompanyMembership, User
from kora.tenancy.module_admin import bind_module_client
from kora.tenancy.module_config import set_module_override
from kora.tenancy.modules import Module
from kora.tenancy.roles import Role
from tests.conftest import CompanyFixture, Mailbox, UserFixture
from tests.ledger_helpers import Ledger, account_id

MakeCompany = Callable[..., CompanyFixture]
MakeUser = Callable[..., UserFixture]
KEY = "kora-test-cle-claude-" + "g" * 32
PHRASE = "Vendu des marchandises pour 1 250 000 GNF en espèces le 05/12/2026"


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
            "operation": "VENTE_COMPTANT",
            "amount": "1 250 000",
            "entry_date": "2026-12-05",
            "nature": _number(prompt, "compte 701"),
            "treasury": _number(prompt, "571 "),
        }

    def structured(self, **kwargs: Any) -> claude.Structured[Any]:
        self.prompts.append(kwargs["user"])
        assert kwargs["schema"] is guided_drafting.GuidedDraft
        assert kwargs["system"] == guided_drafting.SYSTEM
        if self.failure:
            raise claude.ClaudeError(self.failure)
        value: dict[str, Any] = {
            "answerable": True,
            "operation": None,
            "amount": None,
            "entry_date": None,
            "nature": None,
            "treasury": None,
            "target_treasury": None,
            "party": None,
            "vat_included": False,
            "label": "Vente de marchandises",
            "reference": None,
            "understood_as": "Vente de marchandises encaissée en caisse.",
        }
        value.update(self.fields(kwargs["user"]))
        return claude.Structured(
            value=guided_drafting.GuidedDraft(**value),
            model="claude-opus-5-5",
            input_tokens=900,
            output_tokens=60,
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
def ledger(
    client: TestClient, make_company: MakeCompany, module_ia: Callable[[CompanyFixture], None]
) -> Ledger:
    company = make_company()
    module_ia(company)
    ledger = Ledger(client, company)
    ledger.posted(
        [("521", 7_654_321, 0), ("101", 0, 7_654_321)], journal="AN", entry_date="2026-01-01"
    )
    return ledger


def _ask(ledger: Ledger, phrase: str = PHRASE, headers: dict[str, str] | None = None) -> Any:
    return ledger.client.post(
        f"{ledger.base}/ai/guided-drafts",
        headers=headers or ledger.company.headers,
        json={"text": phrase},
    )


def _run(ledger: Ledger, mailbox: Mailbox, phrase: str = PHRASE) -> dict[str, Any]:
    asked = _ask(ledger, phrase)
    assert asked.status_code == 202, asked.text
    assert asked.json()["status"] == "pending"
    mailbox.deliver()
    read = ledger.client.get(
        f"{ledger.base}/ai/guided-drafts/{asked.json()['id']}", headers=ledger.company.headers
    )
    assert read.status_code == 200, read.text
    return dict(read.json())


def _count(db: Session, company: uuid.UUID, table: str) -> int:
    bind_tenant(db, company)
    query = {
        "journal_entries": "SELECT count(*) FROM journal_entries WHERE tenant_id = :t",
        "ai_guided_drafts": "SELECT count(*) FROM ai_guided_drafts WHERE tenant_id = :t",
    }[table]
    value = int(db.execute(text(query), {"t": company}).scalar_one())
    db.rollback()
    return value


def test_desactivee_par_defaut(ledger: Ledger, ia: _FakeEngine) -> None:
    assert _ask(ledger).status_code == 503
    assert ia.prompts == []


def test_module_du_dossier_requis(
    client: TestClient, make_company: MakeCompany, ia: _FakeEngine, activee: None
) -> None:
    ledger = Ledger(client, make_company())
    assert _ask(ledger).status_code == 403
    assert ia.prompts == []


@pytest.mark.usefixtures("activee")
def test_moteur_non_pret_enregistre_sans_appel(
    ledger: Ledger, ia: _FakeEngine, mailbox: Mailbox, monkeypatch: pytest.MonkeyPatch
) -> None:
    with mailbox.retenue():
        asked = _ask(ledger)
        assert asked.status_code == 202
        # Clé retirée entre la demande et l'exécution : le worker n'appelle rien.
        monkeypatch.setattr(get_settings(), "anthropic_api_key", None)
    mailbox.deliver()
    data = ledger.client.get(
        f"{ledger.base}/ai/guided-drafts/{asked.json()['id']}", headers=ledger.company.headers
    ).json()
    assert (data["status"], data["error_code"], data["result"]) == ("failed", "disabled", None)
    assert ia.prompts == []


@pytest.mark.usefixtures("activee")
def test_cas_nominal_pre_remplit_sans_creer_d_ecriture(
    ledger: Ledger, ia: _FakeEngine, mailbox: Mailbox, db: Session
) -> None:
    company = uuid.UUID(str(ledger.company.id))
    before = _count(db, company, "journal_entries")
    data = _run(ledger, mailbox)
    assert data["status"] == "succeeded", data
    result = data["result"]
    headers, base = ledger.company.headers, ledger.base
    assert result["operation"] == "VENTE_COMPTANT"
    assert result["amount"] == "1250000"
    assert result["entry_date"] == "2026-12-05"
    assert result["nature_account_id"] == account_id(ledger.client, base, headers, "701")
    assert result["treasury_account_id"] == account_id(ledger.client, base, headers, "571")
    assert result["accounts"]["treasury"].startswith("571 — ")
    assert result["checks"] == []
    assert data["model"] == "claude-opus-5-5"
    assert _count(db, company, "journal_entries") == before

    (prompt,) = ia.prompts
    assert f"<phrase>\n{PHRASE}\n</phrase>" in prompt
    for secret in ("7654321", "7 654 321", result["treasury_account_id"], str(company)):
        assert secret not in prompt

    # Les paramètres passent tels quels par l'aperçu guidé existant (calcul par Kora).
    preview = ledger.client.post(
        f"{base}/guided-entries/preview",
        headers=headers,
        json={
            "operation": result["operation"],
            "entry_date": result["entry_date"],
            "amount": result["amount"],
            "nature_account_id": result["nature_account_id"],
            "treasury_account_id": result["treasury_account_id"],
        },
    )
    assert preview.status_code == 200, preview.text


@pytest.mark.usefixtures("activee")
def test_audit_sans_la_phrase(ledger: Ledger, ia: _FakeEngine, db: Session) -> None:
    assert _ask(ledger).status_code == 202
    company = uuid.UUID(str(ledger.company.id))
    bind_tenant(db, company)
    events = (
        db.execute(
            text(
                "SELECT payload FROM audit_events WHERE tenant_id = :t "
                "AND action = 'ai_guided_draft.requested'"
            ),
            {"t": company},
        )
        .scalars()
        .all()
    )
    assert events == [{"longueur": len(PHRASE)}]
    db.rollback()


@pytest.mark.usefixtures("activee")
def test_montant_absent_de_la_phrase_laisse_a_saisir(
    ledger: Ledger, ia: _FakeEngine, mailbox: Mailbox
) -> None:
    ia.fields = lambda prompt: {**_FakeEngine.nominal(prompt), "amount": "1 300 000"}
    data = _run(ledger, mailbox)
    assert data["status"] == "succeeded"
    assert data["result"]["amount"] is None
    assert data["result"]["checks"] == ["montant_non_repris"]


@pytest.mark.usefixtures("activee")
def test_date_absente_non_pre_remplie(ledger: Ledger, ia: _FakeEngine, mailbox: Mailbox) -> None:
    ia.fields = lambda prompt: {**_FakeEngine.nominal(prompt), "entry_date": "2026-12-29"}
    data = _run(ledger, mailbox, "Vendu des marchandises pour 1 250 000 GNF en espèces")
    assert data["status"] == "succeeded"
    assert data["result"]["entry_date"] is None
    assert data["result"]["checks"] == ["date_absente_du_texte"]


@pytest.mark.usefixtures("activee")
def test_compte_hors_liste_laisse_vide(ledger: Ledger, ia: _FakeEngine, mailbox: Mailbox) -> None:
    ia.fields = lambda prompt: {**_FakeEngine.nominal(prompt), "treasury": 999}
    data = _run(ledger, mailbox)
    assert data["status"] == "succeeded"
    assert data["result"]["treasury_account_id"] is None
    assert data["result"]["checks"] == ["compte_hors_liste", "tresorerie_a_choisir"]


@pytest.mark.usefixtures("activee")
def test_nature_incoherente_laissee_a_choisir(
    ledger: Ledger, ia: _FakeEngine, mailbox: Mailbox
) -> None:
    ia.fields = lambda prompt: {**_FakeEngine.nominal(prompt), "operation": "ACHAT_COMPTANT"}
    data = _run(ledger, mailbox)
    assert data["status"] == "succeeded"
    assert data["result"]["operation"] == "ACHAT_COMPTANT"
    assert data["result"]["nature_account_id"] is None
    assert data["result"]["checks"] == ["nature_a_choisir"]


@pytest.mark.usefixtures("activee")
def test_echec_du_moteur_enregistre(ledger: Ledger, ia: _FakeEngine, mailbox: Mailbox) -> None:
    ia.failure = "unavailable"
    data = _run(ledger, mailbox)
    assert (data["status"], data["error_code"], data["result"]) == ("failed", "unavailable", None)


@pytest.mark.usefixtures("activee")
def test_phrase_vide_ou_trop_longue(ledger: Ledger, ia: _FakeEngine) -> None:
    assert _ask(ledger, "   ").status_code == 422
    assert _ask(ledger, "x" * 501).status_code == 422
    assert ia.prompts == []


@pytest.mark.usefixtures("activee")
def test_lecteur_sans_droit_de_saisie(
    ledger: Ledger, ia: _FakeEngine, make_user: MakeUser, db: Session
) -> None:
    reader = make_user()
    db.add(
        CompanyMembership(company_id=ledger.company.id, user_id=reader.id, role=Role.PME_LECTEUR)
    )
    db.commit()
    assert _ask(ledger, headers=reader.headers(ledger.client)).status_code == 403
    assert ia.prompts == []


@pytest.mark.usefixtures("activee")
def test_historique_propre_a_chaque_personne(
    ledger: Ledger, ia: _FakeEngine, mailbox: Mailbox, make_user: MakeUser, db: Session
) -> None:
    data = _run(ledger, mailbox)
    url = f"{ledger.base}/ai/guided-drafts"
    listed = ledger.client.get(url, headers=ledger.company.headers).json()
    assert [d["id"] for d in listed] == [data["id"]]

    other = make_user()
    db.add(
        CompanyMembership(company_id=ledger.company.id, user_id=other.id, role=Role.PME_COMPTABLE)
    )
    db.commit()
    colleague = other.headers(ledger.client)
    assert ledger.client.get(url, headers=colleague).json() == []
    assert ledger.client.get(f"{url}/{data['id']}", headers=colleague).status_code == 404


@pytest.mark.usefixtures("activee")
def test_demande_d_un_autre_dossier_introuvable(
    ledger: Ledger, ia: _FakeEngine, mailbox: Mailbox, make_company: MakeCompany, client: TestClient
) -> None:
    data = _run(ledger, mailbox)
    other = make_company(owner=ledger.company.owner)
    response = client.get(
        f"/api/v1/companies/{other.id}/ai/guided-drafts/{data['id']}", headers=other.headers
    )
    assert response.status_code == 404
    listed = client.get(f"/api/v1/companies/{other.id}/ai/guided-drafts", headers=other.headers)
    assert listed.json() == []


@pytest.mark.usefixtures("activee")
def test_rls_isole_les_demandes(
    ledger: Ledger, ia: _FakeEngine, make_company: MakeCompany, db: Session
) -> None:
    assert _ask(ledger).status_code == 202
    company = uuid.UUID(str(ledger.company.id))
    other = uuid.UUID(str(make_company().id))
    assert _count(db, company, "ai_guided_drafts") == 1
    bind_tenant(db, other)
    visible = db.execute(text("SELECT count(*) FROM ai_guided_drafts")).scalar_one()
    assert visible == 0
    db.rollback()
    bind_tenant(db, None)
    assert db.execute(text("SELECT count(*) FROM ai_guided_drafts")).scalar_one() == 0
    db.rollback()


@pytest.mark.usefixtures("activee")
def test_plafond_commun(ledger: Ledger, ia: _FakeEngine, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "ai_claude_requests_per_company_day", 1)
    assert _ask(ledger).status_code == 202
    refused = _ask(ledger)
    assert refused.status_code == 429
    assert refused.headers["Retry-After"]
