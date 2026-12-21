"""Relances automatiques avec message rédigé par l'IA (7F3).

Base PostgreSQL (RLS forcée), Redis et worker Dramatiq réels ; l'API Claude est
remplacée par le double des déclenchements planifiés (aucun appel sortant).

Règles vérifiées : l'option est désactivée par défaut et exige le module « Assistant
IA » et une IA ouverte sur le serveur ; activée, chaque relance due part avec le
paragraphe rédigé par l'IA, champs remplis par Kora, sans relecture, en un seul appel
pour le dossier, l'IA ne recevant ni nom, ni numéro, ni montant ; un message déjà
préparé est réutilisé sans nouvel appel ; tout échec (IA en panne, message refusé
pour chiffre ou menace, plafond atteint, personne disparue) laisse partir la relance
avec le texte standard, et l'audit dit lequel des deux est parti.
"""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.orm import Session

from kora.ai import claude, reminder_drafting
from kora.core.config import get_settings
from kora.models.sales import SalesReminderPolicy
from kora.sales import ai_reminders
from kora.worker.tasks import run_reminder_policy
from tests.conftest import CompanyFixture, Mailbox
from tests.test_ai_automatismes_planifies import (
    _audit,
    _bound,
    _enable,
    _FakeClaude,
    _rappel,
    ia,  # noqa: F401  (fixture réutilisée)
    module_ia,  # noqa: F401  (fixture réutilisée)
)
from tests.test_sales import _dossier
from tests.test_sales_reminders import JOURS_RAPPEL, _jour_iso
from tests.test_sales_reminders_auto import Policies, _facture_echue_auto

MakeCompany = Callable[..., CompanyFixture]
ModuleIa = Callable[[CompanyFixture], None]


@pytest.fixture
def dossier(make_company: MakeCompany, module_ia: ModuleIa) -> CompanyFixture:  # noqa: F811
    company = _dossier(make_company)
    module_ia(company)
    return company


def _politique_ia(client: TestClient, company: CompanyFixture, *, ai_message: bool = True) -> None:
    response = Policies(client, company).put(
        {"enabled": True, "offsets_days": [1, 7, 15], "ai_message": ai_message}
    )
    assert response.status_code == 200, response.text
    assert response.json()["ai_message"] is ai_message


def _relances(client: TestClient, company: CompanyFixture) -> list[Any]:
    response = client.get(f"/api/v1/companies/{company.id}/reminders", headers=company.headers)
    assert response.status_code == 200, response.text
    return list(response.json()["items"])


def _origines(db: Session, company: CompanyFixture) -> list[str]:
    return [e["message"] for e in _audit(db, company, "sales_reminder.auto_created")]


def _run(mailbox: Mailbox, company: CompanyFixture) -> list[Any]:
    """Exécution de la politique par le worker réel ; renvoie les emails partis."""
    run_reminder_policy.send(str(company.id), _jour_iso(JOURS_RAPPEL))
    return list(mailbox.deliver())


# --- Réglage


def test_option_desactivee_par_defaut(
    client: TestClient,
    dossier: CompanyFixture,
    ia: _FakeClaude,  # noqa: F811
) -> None:
    body = Policies(client, dossier).get().json()
    assert body["ai_message"] is False
    assert body["ai_available"] is True


def test_option_refusee_sans_module_ia(
    client: TestClient,
    make_company: MakeCompany,
    ia: _FakeClaude,  # noqa: F811
) -> None:
    company = _dossier(make_company)
    policies = Policies(client, company)
    assert policies.get().json()["ai_available"] is False
    response = policies.put({"enabled": True, "offsets_days": [1], "ai_message": True})
    assert response.status_code == 403, response.text


def test_option_refusee_si_l_ia_est_fermee_sur_le_serveur(
    client: TestClient, dossier: CompanyFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "ai_structured_provider", "disabled")
    policies = Policies(client, dossier)
    assert policies.get().json()["ai_available"] is False
    response = policies.put({"enabled": True, "offsets_days": [1], "ai_message": True})
    assert response.status_code == 422, response.text
    assert policies.get().json()["updated_at"] is None


def test_reglage_audite_avec_la_personne_qui_active(
    client: TestClient,
    dossier: CompanyFixture,
    ia: _FakeClaude,  # noqa: F811
    db: Session,
) -> None:
    _politique_ia(client, dossier)
    events = _audit(db, dossier, "sales_reminder_policy.updated")
    assert events[-1]["message_ia"] is True
    policy = _bound(db, dossier).query(SalesReminderPolicy).one()
    assert str(policy.ai_message_user_id) == str(dossier.owner.id)
    db.rollback()
    _politique_ia(client, dossier, ai_message=False)
    policy = _bound(db, dossier).query(SalesReminderPolicy).one()
    assert policy.ai_message_user_id is None
    db.rollback()


# --- Exécution


def test_sans_option_texte_standard_et_aucun_appel(
    client: TestClient,
    dossier: CompanyFixture,
    ia: _FakeClaude,  # noqa: F811
    mailbox: Mailbox,
    db: Session,
) -> None:
    _facture_echue_auto(client, dossier)
    _politique_ia(client, dossier, ai_message=False)
    _run(mailbox, dossier)
    assert [r["note"] for r in _relances(client, dossier)] == [None]
    assert ia.prompts == []
    assert _origines(db, dossier) == ["standard"]


def test_message_ia_joint_et_envoye_sans_relecture(
    client: TestClient,
    dossier: CompanyFixture,
    ia: _FakeClaude,  # noqa: F811
    mailbox: Mailbox,
    db: Session,
) -> None:
    email = f"ia-{uuid.uuid4().hex[:8]}@exemple.gn"
    _facture_echue_auto(client, dossier, email=email)
    _facture_echue_auto(client, dossier)
    _politique_ia(client, dossier)

    sent = _run(mailbox, dossier)

    # Un seul appel pour le dossier ; l'IA ne reçoit que niveau et ancienneté.
    assert len(ia.prompts) == 1
    assert ia.prompts[0].splitlines()[1:] == [
        "- ref 1 : relance de niveau 1, retard d'environ un mois",
        "- ref 2 : relance de niveau 1, retard d'environ un mois",
    ]
    notes = [r["note"] for r in _relances(client, dossier)]
    assert len(notes) == 2
    for note in notes:
        assert note.startswith("Bonjour Client Relancé-")
        assert "FAC-" in note
        assert "{" not in note
    # Le message part dans l'email, sous le texte standard (montant écrit par Kora).
    mail = next(e for e in sent if e.to == email)
    assert "Merci de la régler ou de nous signaler votre paiement." in mail.text
    assert "Le solde restant à régler s'élève à" in mail.text
    assert _origines(db, dossier) == ["ia", "ia"]
    prepared = _audit(db, dossier, "ai_reminder_drafts.prepared")
    assert prepared[-1]["declencheur"] == "reminder_auto"


def test_meme_jour_pas_de_second_appel_ni_doublon(
    client: TestClient,
    dossier: CompanyFixture,
    ia: _FakeClaude,  # noqa: F811
    mailbox: Mailbox,
) -> None:
    _facture_echue_auto(client, dossier)
    _politique_ia(client, dossier)
    _run(mailbox, dossier)
    _run(mailbox, dossier)
    assert len(_relances(client, dossier)) == 1
    assert len(ia.prompts) == 1


def test_message_prepare_le_matin_reutilise_sans_appel(
    client: TestClient,
    dossier: CompanyFixture,
    ia: _FakeClaude,  # noqa: F811
    mailbox: Mailbox,
    db: Session,
) -> None:
    _facture_echue_auto(client, dossier)
    _enable(client, dossier, reminder_drafts=True)
    assert ai_reminders.prepare(_bound(db, dossier), dossier.id, _rappel()) == 1
    _politique_ia(client, dossier)
    _run(mailbox, dossier)
    assert len(ia.prompts) == 1
    assert _relances(client, dossier)[0]["note"].startswith("Bonjour Client Relancé-")


def _ia_en_panne(refs: list[int]) -> Any:
    raise claude.ClaudeError("unavailable")


@pytest.mark.parametrize(
    "reponse",
    [
        pytest.param(_ia_en_panne, id="ia-en-panne"),
        pytest.param(
            lambda refs: reminder_drafting.ReminderDrafts(
                items=[
                    reminder_drafting.DraftItem(
                        ref=ref, message="Sans règlement, des pénalités s'appliqueront."
                    )
                    for ref in refs
                ]
            ),
            id="menace",
        ),
        pytest.param(
            lambda refs: reminder_drafting.ReminderDrafts(
                items=[
                    reminder_drafting.DraftItem(ref=ref, message="Réglez sous 8 jours.")
                    for ref in refs
                ]
            ),
            id="chiffre",
        ),
    ],
)
def test_echec_de_l_ia_la_relance_part_en_texte_standard(
    client: TestClient,
    *,
    dossier: CompanyFixture,
    ia: _FakeClaude,  # noqa: F811
    mailbox: Mailbox,
    db: Session,
    reponse: Callable[[list[int]], Any],
) -> None:
    email = f"std-{uuid.uuid4().hex[:8]}@exemple.gn"
    _facture_echue_auto(client, dossier, email=email)
    ia.reminders = reponse
    _politique_ia(client, dossier)

    sent = _run(mailbox, dossier)

    assert len(ia.prompts) == 1
    assert [r["note"] for r in _relances(client, dossier)] == [None]
    assert any(e.to == email for e in sent)
    assert _origines(db, dossier) == ["standard"]


def test_plafond_atteint_texte_standard_sans_appel(
    client: TestClient,
    *,
    dossier: CompanyFixture,
    ia: _FakeClaude,  # noqa: F811
    mailbox: Mailbox,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _facture_echue_auto(client, dossier)
    _politique_ia(client, dossier)
    monkeypatch.setattr(get_settings(), "ai_claude_requests_per_company_day", 0)
    _run(mailbox, dossier)
    assert ia.prompts == []
    assert [r["note"] for r in _relances(client, dossier)] == [None]
    assert _origines(db, dossier) == ["standard"]


def test_personne_disparue_texte_standard_sans_appel(
    client: TestClient,
    dossier: CompanyFixture,
    ia: _FakeClaude,  # noqa: F811
    mailbox: Mailbox,
    db: Session,
) -> None:
    _facture_echue_auto(client, dossier)
    _politique_ia(client, dossier)
    # Compte supprimé : la clé étrangère remet la personne à NULL.
    _bound(db, dossier).execute(update(SalesReminderPolicy).values(ai_message_user_id=None))
    db.commit()
    _run(mailbox, dossier)
    assert ia.prompts == []
    assert [r["note"] for r in _relances(client, dossier)] == [None]


# --- Contrôle déterministe des messages


@pytest.mark.parametrize(
    "message",
    [
        "Faute de règlement, nous saisirons le Tribunal.",
        "Des PENALITES de retard seront appliquées.",
        "Nous transmettrons le dossier à notre huissier.",
        "Ceci vaut mise en demeure.",
        "Des intérêts de retard courent.",
    ],
)
def test_message_menacant_refuse(message: str) -> None:
    drafts = reminder_drafting.ReminderDrafts(
        items=[reminder_drafting.DraftItem(ref=1, message=message)]
    )
    assert reminder_drafting.check_drafts(drafts, refs=[1]) == {}


def test_message_courtois_garde() -> None:
    message = "Merci de régler la facture {facture} ; contactez-nous pour poursuivre nos échanges."
    drafts = reminder_drafting.ReminderDrafts(
        items=[reminder_drafting.DraftItem(ref=1, message=message)]
    )
    assert reminder_drafting.check_drafts(drafts, refs=[1]) == {1: message}
