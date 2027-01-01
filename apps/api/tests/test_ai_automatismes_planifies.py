"""Assistant IA 7F2 — déclenchements planifiés : revue commentée du lundi et messages
de relance rédigés.

Base PostgreSQL (RLS forcée), Redis et worker Dramatiq réels ; l'API Claude est
remplacée par un double (aucun appel sortant). Les services sont appelés comme le
worker planifié les appelle (`run_ai_automations`), avec la date du jour choisie par
le test.

Règles vérifiées : rien sans réglage ; la revue ne part que le lundi, une fois par
jour au plus, au nom de la personne qui a enregistré les réglages tant qu'elle reste
membre ; une période sans constat n'appelle pas l'IA. Les relances : un seul appel
pour tout le dossier, l'IA ne reçoit ni nom, ni numéro, ni montant ; un message avec
un chiffre ou un champ inconnu est écarté ; Kora remplit client, facture et échéance ;
un message par facture et par niveau ; rien n'est envoyé ni enregistré comme relance.
"""

import uuid
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from kora.accounting import ai_review
from kora.ai import claude, reminder_drafting, review_commentary
from kora.core.config import get_settings
from kora.db.tenant import bind_tenant
from kora.models.ai import AiReminderDraft, AiReviewCommentary
from kora.models.common import utcnow
from kora.models.identity import CompanyMembership, User
from kora.sales import ai_reminders
from kora.tenancy.module_admin import bind_module_client
from kora.tenancy.module_config import set_module_override
from kora.tenancy.modules import Module
from tests.conftest import CompanyFixture, Mailbox, UserFixture
from tests.ledger_helpers import Ledger
from tests.test_sales import Sales, _dossier
from tests.test_sales_reminders import (
    JOURS_RAPPEL,
    Reminders,
    _au_jour,
    _facture_echue,
    _tier_avec_email,
)

MakeCompany = Callable[..., CompanyFixture]
MakeUser = Callable[..., UserFixture]
KEY = "kora-test-cle-claude-" + "p" * 32
MONDAY = date(2026, 3, 9)


class _FakeClaude:
    def __init__(self) -> None:
        self.prompts: list[str] = []
        self.reminders: Callable[[list[int]], Any] = lambda refs: reminder_drafting.ReminderDrafts(
            items=[
                reminder_drafting.DraftItem(
                    ref=ref,
                    message="Bonjour {client}, la facture {facture} échue le {echeance} "
                    "reste impayée. Merci de la régler ou de nous signaler votre paiement.",
                )
                for ref in refs
            ]
        )

    def structured(self, **kwargs: Any) -> claude.Structured[Any]:
        self.prompts.append(kwargs["user"])
        value: Any
        if kwargs["schema"] is review_commentary.ReviewCommentary:
            value = review_commentary.ReviewCommentary(
                summary="La caisse est la priorité.",
                items=[
                    review_commentary.CommentaryItem(
                        rule="cash_credit_balance", comment="Vérifiez.", action="Ouvrez."
                    )
                ],
            )
        else:
            assert kwargs["schema"] is reminder_drafting.ReminderDrafts
            refs = [int(line.split(" ")[2]) for line in kwargs["user"].splitlines()[1:] if line]
            value = self.reminders(refs)
        return claude.Structured(
            value=value, model="claude-opus-5-5", input_tokens=500, output_tokens=300
        )


@pytest.fixture
def ia(monkeypatch: pytest.MonkeyPatch) -> _FakeClaude:
    fake = _FakeClaude()
    monkeypatch.setattr(claude, "structured", fake.structured)
    settings = get_settings()
    monkeypatch.setattr(settings, "ai_claude_enabled", True)
    monkeypatch.setattr(settings, "anthropic_api_key", SecretStr(KEY))
    return fake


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


def _enable(client: TestClient, company: CompanyFixture, **choices: bool) -> None:
    response = client.put(
        f"/api/v1/companies/{company.id}/ai/automation",
        headers=company.headers,
        json={
            "draft_from_attachment": False,
            "categorize_statements": False,
            **choices,
            "expected_revision": 0,
        },
    )
    assert response.status_code == 200, response.text


def _bound(db: Session, company: CompanyFixture) -> Session:
    bind_tenant(db, uuid.UUID(str(company.id)))
    return db


def _audit(db: Session, company: CompanyFixture, action: str) -> list[Any]:
    company_id = uuid.UUID(str(company.id))
    bind_tenant(db, company_id)
    rows = db.execute(
        text("SELECT payload FROM audit_events WHERE tenant_id = :t AND action = :a ORDER BY id"),
        {"t": company_id, "a": action},
    ).scalars()
    payloads = list(rows)
    db.rollback()
    return payloads


# --- Revue commentée du lundi


@pytest.fixture
def ledger(
    client: TestClient, make_company: MakeCompany, module_ia: Callable[[CompanyFixture], None]
) -> Ledger:
    company = make_company()
    module_ia(company)
    ledger = Ledger(client, company)
    ledger.posted(
        [("601", 400_000, 0), ("571", 0, 400_000)],
        journal="CA",
        entry_date="2026-03-02",
        label="Paiement fournisseur",
    )
    return ledger


def test_revue_sans_reglage_rien_n_est_demande(
    ledger: Ledger, ia: _FakeClaude, db: Session
) -> None:
    assert ai_review.weekly(_bound(db, ledger.company), ledger.company.id, MONDAY) is False
    assert ia.prompts == []


def test_revue_le_lundi_une_fois_par_jour(
    ledger: Ledger, ia: _FakeClaude, mailbox: Mailbox, db: Session
) -> None:
    _enable(ledger.client, ledger.company, weekly_review=True)
    tuesday = MONDAY + timedelta(days=1)
    assert ai_review.weekly(_bound(db, ledger.company), ledger.company.id, tuesday) is False
    assert ai_review.weekly(_bound(db, ledger.company), ledger.company.id, MONDAY) is True
    # Le planificateur passe chaque heure : pas de seconde demande le même jour.
    assert ai_review.weekly(_bound(db, ledger.company), ledger.company.id, MONDAY) is False
    mailbox.deliver()
    latest = ledger.client.get(
        f"{ledger.base}/ai/review-commentaries/latest",
        headers=ledger.company.headers,
        params={"fiscal_year_id": _fiscal_year(ledger), "date_to": MONDAY.isoformat()},
    )
    assert latest.status_code == 200, latest.text
    assert latest.json()["status"] == "succeeded"
    assert len(ia.prompts) == 1
    events = _audit(db, ledger.company, "ai_automation.triggered")
    assert [(e["declencheur"], e["etape"]) for e in events] == [
        ("weekly_review", "revue_commentee")
    ]
    requested = _audit(db, ledger.company, "ai_review_commentary.requested")
    assert len(requested) == 1


def test_revue_sans_constat_n_appelle_pas_l_ia(
    client: TestClient,
    make_company: MakeCompany,
    module_ia: Callable[[CompanyFixture], None],
    ia: _FakeClaude,
    db: Session,
) -> None:
    company = make_company()
    module_ia(company)
    _enable(client, company, weekly_review=True)
    assert ai_review.weekly(_bound(db, company), company.id, MONDAY) is False
    assert ia.prompts == []
    bind_tenant(db, uuid.UUID(str(company.id)))
    assert db.scalar(select(func.count()).select_from(AiReviewCommentary)) == 0
    db.rollback()


def test_revue_ignoree_si_la_personne_n_est_plus_membre(
    ledger: Ledger, ia: _FakeClaude, db: Session
) -> None:
    _enable(ledger.client, ledger.company, weekly_review=True)
    bind_tenant(db, None)
    db.execute(
        delete(CompanyMembership).where(
            CompanyMembership.company_id == ledger.company.id,
            CompanyMembership.user_id == ledger.company.owner.id,
        )
    )
    db.commit()
    assert ai_review.weekly(_bound(db, ledger.company), ledger.company.id, MONDAY) is False
    assert ia.prompts == []


def _fiscal_year(ledger: Ledger) -> str:
    years = ledger.client.get(f"{ledger.base}/fiscal-years", headers=ledger.company.headers).json()
    return str(years[0]["id"])


# --- Messages de relance rédigés


@pytest.fixture
def ventes(
    client: TestClient, make_company: MakeCompany, module_ia: Callable[[CompanyFixture], None]
) -> tuple[Sales, CompanyFixture]:
    company = _dossier(make_company)
    module_ia(company)
    return Sales(client, company), company


def _rappel() -> date:
    return utcnow().date() + timedelta(days=JOURS_RAPPEL)


def _drafts(client: TestClient, company: CompanyFixture) -> Any:
    with _au_jour(client, company):
        response = client.get(
            f"/api/v1/companies/{company.id}/ai/reminder-drafts", headers=company.headers
        )
    assert response.status_code == 200, response.text
    return response.json()


def test_relances_sans_reglage_rien_n_est_prepare(
    client: TestClient, ventes: tuple[Sales, CompanyFixture], ia: _FakeClaude, db: Session
) -> None:
    sales, company = ventes
    _facture_echue(sales, client, company)
    assert ai_reminders.prepare(_bound(db, company), company.id, _rappel()) == 0
    assert ia.prompts == []


def test_relances_preparees_en_un_appel_sans_donnee_client(
    client: TestClient, ventes: tuple[Sales, CompanyFixture], ia: _FakeClaude, db: Session
) -> None:
    sales, company = ventes
    tier = _tier_avec_email(client, company)
    first = _facture_echue(sales, client, company, partner_id=tier)
    second = _facture_echue(sales, client, company)
    # Sans adresse email, une facture n'est pas relançable : pas de message.
    _facture_echue(sales, client, company, partner_id=_tier_avec_email(client, company, email=None))
    _enable(client, company, reminder_drafts=True)

    assert ai_reminders.prepare(_bound(db, company), company.id, _rappel()) == 2
    assert len(ia.prompts) == 1
    # L'IA ne reçoit que la référence locale, le niveau et l'ancienneté en mots.
    assert ia.prompts[0].splitlines()[1:] == [
        "- ref 1 : relance de niveau 1, retard d'environ un mois",
        "- ref 2 : relance de niveau 1, retard d'environ un mois",
    ]

    drafts = {d["document_id"]: d for d in _drafts(client, company)}
    assert set(drafts) == {first, second}
    message = drafts[first]["message"]
    assert message.startswith("Bonjour Client Relancé-")
    assert "{" not in message
    assert "FAC-" in message
    # Numéro complet (#630) : celui que le message cite, pas le raccourci FAC-1.
    assert drafts[first]["display_number"].startswith("FAC-")
    assert drafts[first]["display_number"] in message
    assert drafts[first]["level"] == 1
    # Rien n'est envoyé : aucune relance enregistrée.
    with _au_jour(client, company):
        assert Reminders(client, company).list().json()["items"] == []
    events = _audit(db, company, "ai_reminder_drafts.prepared")
    assert events[0]["factures"] == 2
    assert events[0]["messages"] == 2


def test_relances_une_fois_par_jour_et_par_niveau(
    client: TestClient, ventes: tuple[Sales, CompanyFixture], ia: _FakeClaude, db: Session
) -> None:
    sales, company = ventes
    _facture_echue(sales, client, company)
    _enable(client, company, reminder_drafts=True)
    today = _rappel()
    assert ai_reminders.prepare(_bound(db, company), company.id, today) == 1
    assert ai_reminders.prepare(_bound(db, company), company.id, today) == 0
    # Le lendemain, la facture a déjà son message à ce niveau : pas de nouvel appel.
    tomorrow = today + timedelta(days=1)
    assert ai_reminders.prepare(_bound(db, company), company.id, tomorrow) == 0
    assert len(ia.prompts) == 1


def test_message_avec_chiffre_ou_champ_inconnu_ecarte(
    client: TestClient, ventes: tuple[Sales, CompanyFixture], ia: _FakeClaude, db: Session
) -> None:
    sales, company = ventes
    good = _facture_echue(sales, client, company)
    _facture_echue(sales, client, company)
    _facture_echue(sales, client, company)
    messages = {
        1: "Merci de régler la facture {facture}.",
        2: "Merci de régler les 3 540 000 GNF.",
        3: "Merci de régler avant le {date}.",
    }
    ia.reminders = lambda refs: reminder_drafting.ReminderDrafts(
        items=[reminder_drafting.DraftItem(ref=ref, message=messages[ref]) for ref in refs]
    )
    _enable(client, company, reminder_drafts=True)
    assert ai_reminders.prepare(_bound(db, company), company.id, _rappel()) == 1
    drafts = _drafts(client, company)
    assert [d["document_id"] for d in drafts] == [good]


def test_reference_inconnue_rien_n_est_enregistre(
    client: TestClient, ventes: tuple[Sales, CompanyFixture], ia: _FakeClaude, db: Session
) -> None:
    sales, company = ventes
    _facture_echue(sales, client, company)
    ia.reminders = lambda refs: reminder_drafting.ReminderDrafts(
        items=[reminder_drafting.DraftItem(ref=99, message="Merci de régler {facture}.")]
    )
    _enable(client, company, reminder_drafts=True)
    assert ai_reminders.prepare(_bound(db, company), company.id, _rappel()) == 0
    bind_tenant(db, uuid.UUID(str(company.id)))
    assert db.scalar(select(func.count()).select_from(AiReminderDraft)) == 0
    db.rollback()


def test_relances_plafond_atteint(
    client: TestClient,
    ventes: tuple[Sales, CompanyFixture],
    ia: _FakeClaude,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sales, company = ventes
    _facture_echue(sales, client, company)
    _enable(client, company, reminder_drafts=True)
    monkeypatch.setattr(get_settings(), "ai_claude_requests_per_company_day", 0)
    assert ai_reminders.prepare(_bound(db, company), company.id, _rappel()) == 0
    assert ia.prompts == []


def test_messages_reserves_aux_lecteurs_des_ventes(
    client: TestClient, ventes: tuple[Sales, CompanyFixture], make_company: MakeCompany
) -> None:
    _, company = ventes
    other = make_company()
    response = client.get(
        f"/api/v1/companies/{company.id}/ai/reminder-drafts", headers=other.headers
    )
    assert response.status_code == 404
