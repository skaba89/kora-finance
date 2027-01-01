"""Alerte de fin d'exercice.

Cas réel du 1er janvier 2027 : le dossier n'avait que l'exercice 2026 et plus aucune pièce
datée du jour ne pouvait être enregistrée. Prouve : les niveaux de couverture (ok, fin
proche, non couvert), la proposition d'exercice suivant (contiguë, 12 mois), la création
par la route existante (permission `fiscal_years:manage`), la lecture par tout membre,
le rappel e-mail unique par exercice (chemin du worker, outbox, audit) et l'isolation.

Les dates des dossiers sont relatives à la date réelle : aucun test ne dépend de l'année.
"""

import uuid
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.db.tenant import bind_tenant
from kora.email.sender import OutgoingEmail
from kora.models.audit import AuditEvent
from kora.models.common import utcnow
from kora.organization.fiscal_coverage import (
    ENDING_SOON_DAYS,
    REMINDER_DAYS,
    Period,
    coverage,
    propose_after,
    reminder_due,
)
from kora.organization.fiscal_reminders import MANAGER_ROLES
from kora.tenancy.roles import Role
from kora.worker.tasks import check_fiscal_year_renewal
from tests.conftest import CompanyFixture, Mailbox, UserFixture

MakeUser = Callable[..., UserFixture]
MakeCompany = Callable[..., CompanyFixture]

Y2026 = Period(date(2026, 1, 1), date(2026, 12, 31))


# --- Règles pures (dates fixes, sans base)


def test_jour_de_l_an_sans_exercice_suivant_non_couvert() -> None:
    cov = coverage([Y2026], date(2027, 1, 1))
    assert cov.level == "uncovered"
    assert cov.current is None
    assert cov.days_left is None
    assert cov.proposed == Period(date(2027, 1, 1), date(2027, 12, 31))


@pytest.mark.parametrize(
    ("today", "level", "days_left"),
    [
        (date(2026, 6, 30), "ok", 184),
        (date(2026, 11, 15), "ok", ENDING_SOON_DAYS + 1),
        (date(2026, 11, 16), "ending", ENDING_SOON_DAYS),
        (date(2026, 12, 31), "ending", 0),
    ],
)
def test_fin_proche_a_partir_du_seuil(today: date, level: str, days_left: int) -> None:
    cov = coverage([Y2026], today)
    assert (cov.level, cov.days_left) == (level, days_left)
    assert cov.current == Y2026
    assert cov.proposed == Period(date(2027, 1, 1), date(2027, 12, 31))


def test_exercice_suivant_deja_cree_rien_a_signaler() -> None:
    next_year = Period(date(2027, 1, 1), date(2027, 12, 31))
    cov = coverage([next_year, Y2026], date(2026, 12, 20))
    assert cov.level == "ok"
    assert cov.next_exists is True
    assert reminder_due(cov) is False
    # Proposition après le dernier exercice connu, jamais un chevauchement.
    assert cov.proposed.start == date(2028, 1, 1)


def test_exercice_decale_proposition_de_douze_mois() -> None:
    year = Period(date(2026, 7, 1), date(2027, 6, 30))
    assert propose_after(year.end) == Period(date(2027, 7, 1), date(2028, 6, 30))
    # Fin de février : borne de fin de mois respectée (année bissextile 2028).
    assert propose_after(date(2027, 2, 28)) == Period(date(2027, 3, 1), date(2028, 2, 29))


def test_trou_de_plusieurs_annees_proposition_contigue() -> None:
    """Continuité : l'exercice proposé suit le dernier exercice, même s'il ne couvre pas
    encore la date du jour (le bandeau reste alors affiché)."""
    cov = coverage([Period(date(2024, 1, 1), date(2024, 12, 31))], date(2027, 3, 1))
    assert cov.level == "uncovered"
    assert cov.proposed == Period(date(2025, 1, 1), date(2025, 12, 31))


def test_exercice_futur_jamais_chevauche() -> None:
    """Trou avant un exercice futur : la proposition s'arrête la veille de son début."""
    future = Period(date(2027, 3, 1), date(2028, 2, 29))
    cov = coverage([Y2026, future], date(2027, 1, 15))
    assert cov.level == "uncovered"
    assert cov.proposed == Period(date(2027, 1, 1), date(2027, 2, 28))


def test_premier_exercice_pas_encore_commence() -> None:
    """Dossier créé avant le début de son premier exercice : aucune date passée proposée."""
    first = Period(date(2026, 7, 1), date(2027, 6, 30))
    cov = coverage([first], date(2026, 6, 15))
    assert cov.level == "uncovered"
    assert cov.proposed == Period(date(2026, 6, 15), date(2026, 6, 30))


@pytest.mark.parametrize(
    ("days_left", "due"), [(REMINDER_DAYS + 1, False), (REMINDER_DAYS, True), (0, True)]
)
def test_rappel_a_trente_jours(days_left: int, due: bool) -> None:
    today = Y2026.end - timedelta(days=days_left)
    assert reminder_due(coverage([Y2026], today)) is due


def test_destinataires_du_rappel_issus_de_la_matrice() -> None:
    assert set(MANAGER_ROLES) == {Role.PME_DIRIGEANT.value, Role.PME_COMPTABLE.value}


# --- Route et création (base réelle)


def _company(make_company: MakeCompany, start: date, end: date) -> CompanyFixture:
    return make_company(
        first_fiscal_year={"start_date": start.isoformat(), "end_date": end.isoformat()}
    )


def _coverage(
    client: TestClient, company: CompanyFixture, headers: dict[str, str]
) -> dict[str, Any]:
    response = client.get(f"/api/v1/companies/{company.id}/fiscal-years/coverage", headers=headers)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def test_fin_proche_puis_creation_en_un_clic(client: TestClient, make_company: MakeCompany) -> None:
    today = utcnow().date()
    end = today + timedelta(days=20)
    company = _company(make_company, end - timedelta(days=364), end)

    body = _coverage(client, company, company.headers)
    assert body["level"] == "ending"
    assert body["days_left"] == 20
    assert body["next_exists"] is False
    assert body["current_end"] == end.isoformat()
    assert body["proposed_start"] == (end + timedelta(days=1)).isoformat()
    assert body["ending_soon_days"] == ENDING_SOON_DAYS

    created = client.post(
        f"/api/v1/companies/{company.id}/fiscal-years",
        headers=company.headers,
        json={"start_date": body["proposed_start"], "end_date": body["proposed_end"]},
    )
    assert created.status_code == 201, created.text
    after = _coverage(client, company, company.headers)
    assert after["level"] == "ok"
    assert after["next_exists"] is True
    # L'exercice en cours n'est ni clôturé ni modifié.
    years = client.get(
        f"/api/v1/companies/{company.id}/fiscal-years", headers=company.headers
    ).json()
    assert [y["status"] for y in years] == ["OPEN", "OPEN"]


def test_aucun_exercice_ne_couvre_aujourd_hui(
    client: TestClient, make_company: MakeCompany
) -> None:
    yesterday = utcnow().date() - timedelta(days=1)
    company = _company(make_company, yesterday - timedelta(days=364), yesterday)
    body = _coverage(client, company, company.headers)
    assert body["level"] == "uncovered"
    assert body["current_start"] is None
    assert body["proposed_start"] == utcnow().date().isoformat()


def test_tout_membre_voit_l_alerte_seul_le_gestionnaire_cree(
    client: TestClient, make_user: MakeUser, make_company: MakeCompany
) -> None:
    today = utcnow().date()
    end = today + timedelta(days=10)
    company = _company(make_company, end - timedelta(days=364), end)
    # Lecteur (et non un rôle métier 0080) : un rôle métier resté en base bloquerait le
    # retour arrière de schéma exercé par tests/test_ledger_invariants.py.
    member = make_user()
    added = client.post(
        f"/api/v1/companies/{company.id}/members",
        headers=company.headers,
        json={"email": member.email, "role": Role.PME_LECTEUR.value},
    )
    assert added.status_code == 201, added.text
    headers = member.headers(client)
    body = _coverage(client, company, headers)
    assert body["level"] == "ending"
    refused = client.post(
        f"/api/v1/companies/{company.id}/fiscal-years",
        headers=headers,
        json={"start_date": body["proposed_start"], "end_date": body["proposed_end"]},
    )
    assert refused.status_code == 403, refused.text


def test_alerte_invisible_depuis_un_autre_dossier(
    client: TestClient, make_company: MakeCompany
) -> None:
    mine, other = make_company(), make_company()
    response = client.get(
        f"/api/v1/companies/{other.id}/fiscal-years/coverage", headers=mine.headers
    )
    assert response.status_code == 404, response.text


# --- Rappel e-mail (chemin du worker)


def _run(mailbox: Mailbox, company: CompanyFixture, day: date) -> list[OutgoingEmail]:
    before = len(mailbox.deliver())
    check_fiscal_year_renewal.send(str(company.id), day.isoformat())
    return mailbox.deliver()[before:]


def test_rappel_unique_par_exercice_aux_gestionnaires(
    client: TestClient,
    db: Session,
    *,
    make_user: MakeUser,
    make_company: MakeCompany,
    mailbox: Mailbox,
) -> None:
    today = utcnow().date()
    end = today + timedelta(days=40)
    company = _company(make_company, end - timedelta(days=364), end)
    accountant, reader = make_user(), make_user()
    for user, role in ((accountant, Role.PME_COMPTABLE), (reader, Role.PME_LECTEUR)):
        added = client.post(
            f"/api/v1/companies/{company.id}/members",
            headers=company.headers,
            json={"email": user.email, "role": role.value},
        )
        assert added.status_code == 201, added.text

    # Avant le seuil de 30 jours : rien.
    assert _run(mailbox, company, end - timedelta(days=REMINDER_DAYS + 1)) == []
    first = _run(mailbox, company, end - timedelta(days=REMINDER_DAYS))
    assert sorted(m.to for m in first) == sorted([company.owner.email, accountant.email])
    owner = next(m for m in first if m.to == company.owner.email)
    assert end.isoformat() in owner.text
    assert "il reste 30 jour(s)" in owner.text
    assert f"/dossiers/{company.id}/parametres/exercices" in owner.text
    # Rejoué le même jour puis les jours suivants : jamais de second rappel.
    assert _run(mailbox, company, end - timedelta(days=REMINDER_DAYS)) == []
    assert _run(mailbox, company, end - timedelta(days=5)) == []
    assert _run(mailbox, company, end) == []

    bind_tenant(db, company.id)
    events = list(
        db.scalars(
            select(AuditEvent).where(
                AuditEvent.tenant_id == company.id,
                AuditEvent.action == "fiscal_year.renewal_reminded",
            )
        )
    )
    assert len(events) == 1
    assert events[0].payload["destinataires"] == 2
    assert events[0].payload["fin"] == end.isoformat()
    db.rollback()


def test_pas_de_rappel_si_l_exercice_suivant_existe(
    client: TestClient, make_company: MakeCompany, mailbox: Mailbox
) -> None:
    today = utcnow().date()
    end = today + timedelta(days=40)
    company = _company(make_company, end - timedelta(days=364), end)
    created = client.post(
        f"/api/v1/companies/{company.id}/fiscal-years",
        headers=company.headers,
        json={
            "start_date": (end + timedelta(days=1)).isoformat(),
            "end_date": (end + timedelta(days=365)).isoformat(),
        },
    )
    assert created.status_code == 201, created.text
    assert _run(mailbox, company, end - timedelta(days=10)) == []


def test_dossier_inconnu_ignore(mailbox: Mailbox) -> None:
    before = len(mailbox.deliver())
    check_fiscal_year_renewal.send(str(uuid.uuid4()), None)
    assert mailbox.deliver()[before:] == []
