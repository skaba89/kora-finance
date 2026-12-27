"""Assistant IA 7E — revue commentée du dossier.

Base PostgreSQL (RLS forcée), Redis et worker Dramatiq réels ; l'API Claude est
remplacée par un double qui renvoie le commentaire choisi par le test (aucun appel
sortant).

Règles vérifiées : désactivée par défaut (serveur et module du dossier), l'IA ne reçoit
que les codes de règle, leur gravité et leur nombre (ni libellé, ni tiers, ni montant),
commentaire refusé s'il cite une règle absente, la répète ou contient un chiffre,
constats figés à la demande, une seule demande en cours par période, commentaire
partagé par les membres du dossier, plafonds communs avec 7B/7C/7D, lecture seule.
"""

import uuid
from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.orm import Session

from kora.accounting import review
from kora.ai import claude, review_commentary
from kora.core.config import get_settings
from kora.db.tenant import bind_tenant
from kora.models.common import utcnow
from kora.models.identity import CompanyMembership, User
from kora.tenancy.module_admin import bind_module_client
from kora.tenancy.module_config import set_module_override
from kora.tenancy.modules import Module
from kora.tenancy.roles import Role
from tests.conftest import CompanyFixture, Mailbox, UserFixture
from tests.ledger_helpers import Ledger

MakeCompany = Callable[..., CompanyFixture]
MakeUser = Callable[..., UserFixture]
KEY = "kora-test-cle-claude-" + "r" * 32


def _item(
    rule: str, comment: str = "Vérifiez ce point.", action: str = "Ouvrez le grand livre."
) -> Any:
    return review_commentary.CommentaryItem(rule=rule, comment=comment, action=action)


def _commentary(*items: Any, summary: str = "La caisse est la priorité.") -> Any:
    return review_commentary.ReviewCommentary(summary=summary, items=list(items))


GOOD = _commentary(
    _item("cash_credit_balance", "Une sortie de caisse a peut-être été saisie sans l'entrée."),
    _item("duplicate_entries"),
    _item("missing_attachment"),
)


class _FakeClaude:
    def __init__(self) -> None:
        self.prompts: list[str] = []
        self.value: Any = GOOD
        self.failure: str | None = None

    def structured(self, **kwargs: Any) -> claude.Structured[Any]:
        self.prompts.append(kwargs["user"])
        assert kwargs["schema"] is review_commentary.ReviewCommentary
        assert kwargs["system"] == review_commentary.SYSTEM
        if self.failure:
            raise claude.ClaudeError(self.failure)
        return claude.Structured(
            value=self.value, model="claude-opus-5-5", input_tokens=900, output_tokens=400
        )


@pytest.fixture
def ia(monkeypatch: pytest.MonkeyPatch) -> _FakeClaude:
    fake = _FakeClaude()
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
    achat = [("601", 250_000, 0), ("401", 0, 250_000)]
    # Doublon probable (même journal, date, montant et libellé).
    ledger.posted(achat, journal="AC", entry_date="2026-03-05", label="Achat de ciment Lafarge")
    ledger.posted(achat, journal="AC", entry_date="2026-03-05", label="Achat de ciment Lafarge")
    # Caisse créditrice.
    ledger.posted(
        [("601", 400_000, 0), ("571", 0, 400_000)],
        journal="CA",
        entry_date="2026-03-08",
        label="Paiement Mamadou Diallo",
    )
    return ledger


def _fiscal_year(ledger: Ledger) -> str:
    years = ledger.client.get(f"{ledger.base}/fiscal-years", headers=ledger.company.headers).json()
    return str(years[0]["id"])


def _ask(ledger: Ledger, **period: str) -> Any:
    return ledger.client.post(
        f"{ledger.base}/ai/review-commentaries",
        headers=ledger.company.headers,
        json={"fiscal_year_id": _fiscal_year(ledger), **period},
    )


def _latest(ledger: Ledger, headers: dict[str, str] | None = None, **period: str) -> Any:
    response = ledger.client.get(
        f"{ledger.base}/ai/review-commentaries/latest",
        headers=headers or ledger.company.headers,
        params={"fiscal_year_id": _fiscal_year(ledger), **period},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _commented(ledger: Ledger, ia: _FakeClaude, mailbox: Mailbox, value: Any = GOOD) -> Any:
    ia.value = value
    asked = _ask(ledger)
    assert asked.status_code == 202, asked.text
    mailbox.deliver()
    data = _latest(ledger)
    assert data["id"] == asked.json()["id"]
    return data


def test_desactivee_par_defaut(ledger: Ledger, ia: _FakeClaude) -> None:
    assert _ask(ledger).status_code == 503
    assert ia.prompts == []


def test_module_du_dossier_requis(
    client: TestClient, make_company: MakeCompany, ia: _FakeClaude, activee: None
) -> None:
    assert _ask(Ledger(client, make_company())).status_code == 403
    assert ia.prompts == []


@pytest.mark.usefixtures("activee")
def test_rien_a_commenter_sans_constat(
    client: TestClient,
    make_company: MakeCompany,
    module_ia: Callable[[CompanyFixture], None],
    ia: _FakeClaude,
) -> None:
    company = make_company()
    module_ia(company)
    response = _ask(Ledger(client, company))
    assert response.status_code == 422
    assert ia.prompts == []


@pytest.mark.usefixtures("activee")
def test_l_ia_ne_recoit_que_les_codes_et_les_nombres(
    ledger: Ledger, ia: _FakeClaude, mailbox: Mailbox
) -> None:
    _commented(ledger, ia, mailbox)
    (prompt,) = ia.prompts
    assert "cash_credit_balance (gravité : important, nombre : 1)" in prompt
    assert "duplicate_entries (gravité : attention, nombre : 1)" in prompt
    assert "missing_attachment (gravité : info, nombre : 3)" in prompt
    assert "du 2026-01-01 au 2026-12-31 (exercice en cours)" in prompt
    for secret in ("Mamadou", "Diallo", "ciment", "Lafarge", "400000", "250000", "400 000", "571"):
        assert secret not in prompt


@pytest.mark.usefixtures("activee")
def test_commentaire_enregistre_avec_les_constats_figes(
    ledger: Ledger, ia: _FakeClaude, mailbox: Mailbox
) -> None:
    data = _commented(ledger, ia, mailbox)
    assert data["status"] == "succeeded", data
    assert data["model"] == "claude-opus-5-5"
    assert (data["date_from"], data["date_to"]) == ("2026-01-01", "2026-12-31")
    assert data["findings"] == [
        {"rule": "cash_credit_balance", "severity": "important", "count": 1},
        {"rule": "duplicate_entries", "severity": "attention", "count": 1},
        {"rule": "missing_attachment", "severity": "info", "count": 3},
    ]
    commentary = data["commentary"]
    assert commentary["summary"] == "La caisse est la priorité."
    assert [i["rule"] for i in commentary["items"]] == [
        "cash_credit_balance",
        "duplicate_entries",
        "missing_attachment",
    ]
    # Les constats restent figés même si la comptabilité change ensuite.
    ledger.posted([("571", 400_000, 0), ("101", 0, 400_000)], journal="CA", entry_date="2026-03-09")
    assert _latest(ledger)["findings"] == data["findings"]


@pytest.mark.usefixtures("activee")
@pytest.mark.parametrize(
    ("value", "code"),
    [
        (_commentary(_item("unusual_amount")), "unknown_rule"),
        (_commentary(_item("not_a_rule")), "unknown_rule"),
        (_commentary(_item("old_drafts")), "unknown_rule"),
        (_commentary(_item("duplicate_entries"), _item("duplicate_entries")), "duplicate_rule"),
        (
            _commentary(_item("duplicate_entries", "Il y a 2 écritures identiques.")),
            "figures_in_text",
        ),
        (
            _commentary(_item("duplicate_entries", action="Contre-passez l'écriture n° 12.")),
            "figures_in_text",
        ),
        (_commentary(summary="Caisse à -400 000 GNF."), "figures_in_text"),
        (_commentary(summary="   "), "empty"),
    ],
)
def test_commentaire_refuse(
    ledger: Ledger, ia: _FakeClaude, mailbox: Mailbox, value: Any, code: str
) -> None:
    data = _commented(ledger, ia, mailbox, value)
    assert (data["status"], data["error_code"], data["commentary"]) == ("failed", code, None)
    assert data["model"] == "claude-opus-5-5"  # coût enregistré même en cas de refus


@pytest.mark.usefixtures("activee")
def test_echec_de_l_ia_enregistre(ledger: Ledger, ia: _FakeClaude, mailbox: Mailbox) -> None:
    ia.failure = "unavailable"
    data = _commented(ledger, ia, mailbox)
    assert (data["status"], data["error_code"], data["commentary"]) == (
        "failed",
        "unavailable",
        None,
    )


@pytest.mark.usefixtures("activee")
def test_une_seule_demande_en_cours_par_periode(
    ledger: Ledger, ia: _FakeClaude, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Sans worker : la première demande reste en cours. La seconde la renvoie, sans
    # consommer le plafond (fixé à une demande) ni créer un second appel.
    monkeypatch.setattr(get_settings(), "ai_claude_requests_per_company_day", 1)
    first = _ask(ledger)
    second = _ask(ledger)
    assert (first.status_code, second.status_code) == (202, 202)
    assert first.json()["id"] == second.json()["id"]
    assert second.json()["status"] == "pending"
    assert ia.prompts == []


@pytest.mark.usefixtures("activee")
def test_demande_perdue_remplacee(ledger: Ledger, ia: _FakeClaude, db: Session) -> None:
    first = _ask(ledger).json()
    company = uuid.UUID(str(ledger.company.id))
    bind_tenant(db, company)
    db.execute(
        text("UPDATE ai_review_commentaries SET created_at = :at WHERE id = :id"),
        {"at": utcnow() - timedelta(minutes=11), "id": first["id"]},
    )
    db.commit()
    assert _latest(ledger)["status"] == "expired"
    second = _ask(ledger)
    assert second.status_code == 202
    assert second.json()["id"] != first["id"]


@pytest.mark.usefixtures("activee")
def test_dernier_commentaire_par_periode_et_partage(
    ledger: Ledger, ia: _FakeClaude, mailbox: Mailbox, make_user: MakeUser, db: Session
) -> None:
    data = _commented(ledger, ia, mailbox)
    assert _latest(ledger, date_from="2026-03-01", date_to="2026-03-31") is None
    reader = make_user()
    db.add(
        CompanyMembership(company_id=ledger.company.id, user_id=reader.id, role=Role.PME_LECTEUR)
    )
    db.commit()
    shared = _latest(ledger, headers=reader.headers(ledger.client))
    assert shared["id"] == data["id"]


@pytest.mark.usefixtures("activee")
def test_exercice_d_un_autre_dossier_introuvable(
    ledger: Ledger, ia: _FakeClaude, make_company: MakeCompany, client: TestClient
) -> None:
    other = make_company(owner=ledger.company.owner)
    response = client.get(
        f"/api/v1/companies/{other.id}/ai/review-commentaries/latest",
        headers=other.headers,
        params={"fiscal_year_id": _fiscal_year(ledger)},
    )
    assert response.status_code == 404
    asked = client.post(
        f"/api/v1/companies/{other.id}/ai/review-commentaries",
        headers=other.headers,
        json={"fiscal_year_id": _fiscal_year(ledger)},
    )
    assert asked.status_code in (403, 404)
    assert ia.prompts == []


@pytest.mark.usefixtures("activee")
def test_lecture_seule_et_audit(
    ledger: Ledger, ia: _FakeClaude, mailbox: Mailbox, db: Session
) -> None:
    company = uuid.UUID(str(ledger.company.id))
    bind_tenant(db, company)
    count = text("SELECT count(*) FROM journal_entries WHERE tenant_id = :t")
    before = db.execute(count, {"t": company}).scalar_one()
    _commented(ledger, ia, mailbox)
    bind_tenant(db, company)
    assert db.execute(count, {"t": company}).scalar_one() == before
    events = (
        db.execute(
            text(
                "SELECT payload FROM audit_events WHERE tenant_id = :t "
                "AND action = 'ai_review_commentary.requested'"
            ),
            {"t": company},
        )
        .scalars()
        .all()
    )
    assert len(events) == 1
    assert events[0]["constats"] == [
        "cash_credit_balance",
        "duplicate_entries",
        "missing_attachment",
    ]
    assert (events[0]["date_from"], events[0]["date_to"]) == ("2026-01-01", "2026-12-31")
    db.rollback()


@pytest.mark.usefixtures("activee")
def test_plafond_commun(
    ledger: Ledger, ia: _FakeClaude, mailbox: Mailbox, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "ai_claude_requests_per_company_day", 1)
    assert _ask(ledger).status_code == 202
    mailbox.deliver()
    refused = _ask(ledger)
    assert refused.status_code == 429
    assert refused.headers["Retry-After"]


def test_regles_decrites_pour_l_ia_identiques_a_la_revue() -> None:
    assert set(review_commentary.RULES) == {rule.value for rule in review.Rule}
    assert "AUCUN chiffre" in review_commentary.SYSTEM
    for description in review_commentary.RULES.values():
        assert description


def test_descriptions_des_regles_sans_chiffre() -> None:
    """Toute réponse contenant un chiffre est rejetée : les descriptions envoyées au
    modèle n'en contiennent donc aucun, sinon il les recopie (qualification du 27-12)."""
    assert all(not any(ch.isdigit() for ch in text) for text in review_commentary.RULES.values())
