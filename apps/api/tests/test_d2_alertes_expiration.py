"""D2-a : alertes d'expiration de licence.

Prouve les paliers (30, 7, 1 jour(s), puis expirée), l'idempotence (une alerte par palier,
même si le balayage tourne plusieurs fois), l'absence d'alerte quand une suite est déjà
programmée, l'isolation entre dossiers, l'audit, et l'absence de tout prix dans les
messages. Le chemin est celui du worker : tâche par dossier, tenant lié, outbox.
"""

import uuid
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select, text
from sqlalchemy.orm import Session

from kora.core.config import get_settings
from kora.db.tenant import bind_tenant
from kora.email.sender import OutgoingEmail
from kora.models.audit import AuditEvent
from kora.models.common import utcnow
from kora.models.identity import User
from kora.models.licenses import LicenseExpiryNotice
from kora.tenancy.license_expiry import due_threshold
from kora.worker.tasks import check_license_expiry
from tests.conftest import CompanyFixture, Mailbox, UserFixture

MakeUser = Callable[..., UserFixture]
MakeCompany = Callable[..., CompanyFixture]
SALES = "ventes-d2@exemple.gn"


@pytest.mark.parametrize(
    ("days_left", "expected"),
    [
        (45, None),
        (31, None),
        (30, 30),
        (25, 30),
        (8, 30),
        (7, 7),
        (2, 7),
        (1, 1),
        (0, 0),
        (-6, 0),
        (-7, None),
    ],
)
def test_palier_du(days_left: int, expected: int | None) -> None:
    today = date(2026, 12, 28)
    assert due_threshold(ends_on=today + timedelta(days=days_left), today=today) == expected


def _admin_headers(client: TestClient, db: Session, make_user: MakeUser) -> dict[str, str]:
    admin = make_user()
    db.get_one(User, admin.id).is_platform_admin = True
    db.commit()
    headers: dict[str, str] = admin.headers(client)
    return headers


def _offer(client: TestClient, headers: dict[str, str]) -> str:
    code = f"d2-{uuid.uuid4().hex}"
    response = client.post(
        "/api/v1/platform/commercial-offers",
        headers=headers,
        json={"code": code, "version": 1, "modules": ["accounting"]},
    )
    assert response.status_code == 201, response.text
    return code


def _license(
    client: TestClient,
    headers: dict[str, str],
    company: CompanyFixture,
    code: str,
    *,
    starts_on: date,
    ends_on: date,
    kind: str = "trial",
) -> str:
    response = client.post(
        f"/api/v1/platform/module-clients/{company.id}/licenses",
        headers=headers,
        json={
            "offer_code": code,
            "offer_version": 1,
            "kind": kind,
            "starts_on": starts_on.isoformat(),
            "ends_on": ends_on.isoformat(),
            "reason": "Essai D2-a",
        },
    )
    assert response.status_code == 201, response.text
    license_id: str = response.json()["id"]
    return license_id


def _run(mailbox: Mailbox, company: CompanyFixture, day: date) -> list[OutgoingEmail]:
    before = len(mailbox.deliver())
    check_license_expiry.send(str(company.id), day.isoformat())
    return mailbox.deliver()[before:]


@pytest.fixture
def sales_email(monkeypatch: pytest.MonkeyPatch) -> str:
    monkeypatch.setattr(get_settings(), "sales_email", SALES)
    return SALES


def test_paliers_idempotents_puis_expiration(
    client: TestClient,
    db: Session,
    *,
    make_user: MakeUser,
    make_company: MakeCompany,
    mailbox: Mailbox,
    sales_email: str,
) -> None:
    headers = _admin_headers(client, db, make_user)
    company = make_company()
    today = utcnow().date()
    ends_on = today + timedelta(days=30)
    license_id = _license(
        client, headers, company, _offer(client, headers), starts_on=today, ends_on=ends_on
    )

    first = _run(mailbox, company, today)
    assert sorted(m.to for m in first) == sorted([company.owner.email, sales_email])
    owner = next(m for m in first if m.to == company.owner.email)
    last_day = (ends_on - timedelta(days=1)).isoformat()
    assert "période d'essai" in owner.text
    assert last_day in owner.text
    assert "il reste 30 jour(s)" in owner.text
    # Aucun prix, aucun montant : seule la date et le nombre de jours figurent.
    assert "GNF" not in owner.text
    internal = next(m for m in first if m.to == sales_email)
    assert str(company.id) in internal.text

    # Même jour, balayage rejoué : aucune nouvelle alerte.
    assert _run(mailbox, company, today) == []
    # Jours suivants sans changement de palier : rien.
    assert _run(mailbox, company, today + timedelta(days=10)) == []
    # Palier 7, puis 1, puis expiration.
    seven = _run(mailbox, company, ends_on - timedelta(days=7))
    assert any("il reste 7 jour(s)" in m.text for m in seven if m.to == company.owner.email)
    assert len(_run(mailbox, company, ends_on - timedelta(days=1))) == 2
    expired = _run(mailbox, company, ends_on)
    assert any("a pris fin le" in m.text for m in expired if m.to == company.owner.email)
    assert _run(mailbox, company, ends_on + timedelta(days=1)) == []
    assert _run(mailbox, company, ends_on + timedelta(days=30)) == []

    bind_tenant(db, company.id)
    thresholds = sorted(
        db.scalars(
            select(LicenseExpiryNotice.threshold_days).where(
                LicenseExpiryNotice.license_id == uuid.UUID(license_id)
            )
        )
    )
    assert thresholds == [0, 1, 7, 30]
    events = list(
        db.scalars(
            select(AuditEvent).where(
                AuditEvent.tenant_id == company.id,
                AuditEvent.action == "commercial.license_expiry_notified",
            )
        )
    )
    assert sorted(e.payload["palier_jours"] for e in events) == [0, 1, 7, 30]
    assert all(e.payload["destinataires"] == 1 for e in events)
    db.rollback()


def test_suite_deja_programmee_aucune_alerte(
    client: TestClient,
    db: Session,
    *,
    make_user: MakeUser,
    make_company: MakeCompany,
    mailbox: Mailbox,
    sales_email: str,
) -> None:
    headers = _admin_headers(client, db, make_user)
    company = make_company()
    code = _offer(client, headers)
    today = utcnow().date()
    ends_on = today + timedelta(days=7)
    _license(client, headers, company, code, starts_on=today, ends_on=ends_on)
    _license(
        client,
        headers,
        company,
        code,
        starts_on=ends_on,
        ends_on=ends_on + timedelta(days=365),
        kind="paid",
    )
    assert _run(mailbox, company, today) == []
    assert _run(mailbox, company, ends_on - timedelta(days=1)) == []


def test_dossier_sans_licence_et_isolation(
    client: TestClient,
    db: Session,
    *,
    make_user: MakeUser,
    make_company: MakeCompany,
    mailbox: Mailbox,
    sales_email: str,
) -> None:
    headers = _admin_headers(client, db, make_user)
    licensed, other = make_company(), make_company()
    today = utcnow().date()
    _license(
        client,
        headers,
        licensed,
        _offer(client, headers),
        starts_on=today,
        ends_on=today + timedelta(days=1),
    )
    assert _run(mailbox, other, today) == []
    assert len(_run(mailbox, licensed, today)) == 2

    # Sous le tenant de l'autre dossier, aucune alerte n'est visible (RLS).
    bind_tenant(db, other.id)
    assert db.scalar(select(func.count()).select_from(LicenseExpiryNotice)) == 0
    db.rollback()


def test_sans_adresse_commerciale_seuls_les_dirigeants(
    client: TestClient,
    db: Session,
    *,
    make_user: MakeUser,
    make_company: MakeCompany,
    mailbox: Mailbox,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(get_settings(), "sales_email", None)
    headers = _admin_headers(client, db, make_user)
    company = make_company()
    today = utcnow().date()
    _license(
        client,
        headers,
        company,
        _offer(client, headers),
        starts_on=today,
        ends_on=today + timedelta(days=3),
        kind="paid",
    )
    sent: list[Any] = _run(mailbox, company, today)
    assert [m.to for m in sent] == [company.owner.email]
    assert "abonnement" in sent[0].text


# --- D2-b : situation de licence montrée dans l'application --------------------------


def _standing(client: TestClient, company: CompanyFixture) -> dict[str, Any]:
    response = client.get(
        f"/api/v1/companies/{company.id}/license-standing", headers=company.headers
    )
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def test_situation_bandeau_selon_la_licence(
    client: TestClient, db: Session, *, make_user: MakeUser, make_company: MakeCompany
) -> None:
    headers = _admin_headers(client, db, make_user)
    code = _offer(client, headers)
    today = utcnow().date()

    unlicensed = make_company()
    assert _standing(client, unlicensed) == {
        "status": "none",
        "kind": None,
        "last_day": None,
        "days_left": None,
        "banner": False,
    }

    trial = make_company()
    _license(client, headers, trial, code, starts_on=today, ends_on=today + timedelta(days=14))
    assert _standing(client, trial) == {
        "status": "trial",
        "kind": "trial",
        "last_day": (today + timedelta(days=13)).isoformat(),
        "days_left": 14,
        "banner": True,
    }

    long_paid = make_company()
    _license(
        client,
        headers,
        long_paid,
        code,
        starts_on=today,
        ends_on=today + timedelta(days=365),
        kind="paid",
    )
    assert _standing(client, long_paid)["banner"] is False

    ending = make_company()
    _license(
        client,
        headers,
        ending,
        code,
        starts_on=today,
        ends_on=today + timedelta(days=30),
        kind="paid",
    )
    assert _standing(client, ending)["banner"] is True

    renewed = make_company()
    end = today + timedelta(days=5)
    _license(client, headers, renewed, code, starts_on=today, ends_on=end, kind="paid")
    _license(
        client,
        headers,
        renewed,
        code,
        starts_on=end,
        ends_on=end + timedelta(days=365),
        kind="paid",
    )
    assert _standing(client, renewed) == {
        "status": "active",
        "kind": "paid",
        "last_day": (end - timedelta(days=1)).isoformat(),
        "days_left": 5,
        "banner": False,
    }

    scheduled = make_company()
    _license(
        client,
        headers,
        scheduled,
        code,
        starts_on=today + timedelta(days=3),
        ends_on=today + timedelta(days=60),
        kind="paid",
    )
    assert _standing(client, scheduled)["status"] == "scheduled"
    assert _standing(client, scheduled)["banner"] is False


def test_situation_expiree_affiche_le_bandeau(
    client: TestClient,
    db: Session,
    owner_engine: Engine,
    *,
    make_user: MakeUser,
    make_company: MakeCompany,
) -> None:
    """Une période passée ne peut pas être créée par l'API (pas de rétroactivité) :
    elle est insérée avec le rôle propriétaire, comme une licence arrivée à échéance."""
    headers = _admin_headers(client, db, make_user)
    code = _offer(client, headers)
    company = make_company()
    today = utcnow().date()
    with owner_engine.begin() as connection:
        # La RLS est forcée pour le propriétaire aussi : le tenant est lié à la transaction.
        connection.execute(
            text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(company.id)}
        )
        connection.execute(
            text(
                "INSERT INTO commercial_license_periods "
                "(id, tenant_id, offer_code, offer_version, kind, starts_on, ends_on) "
                "VALUES (:id, :tenant, :code, 1, 'paid', :start, :end)"
            ),
            {
                "id": uuid.uuid4(),
                "tenant": company.id,
                "code": code,
                "start": today - timedelta(days=40),
                "end": today - timedelta(days=2),
            },
        )
    body = _standing(client, company)
    assert body["status"] == "expired"
    assert body["days_left"] == -2
    assert body["banner"] is True


# --- D2-c : échéances dans la console DSIG ---------------------------------------------


def _overview(
    client: TestClient, headers: dict[str, str], *, expiring: bool
) -> dict[str, dict[str, Any]]:
    """Toutes les pages de la vue, indexées par dossier (la base de test est partagée)."""
    items: dict[str, dict[str, Any]] = {}
    offset = 0
    while True:
        response = client.get(
            "/api/v1/platform/license-overview",
            headers=headers,
            params={"expiring": expiring, "limit": 200, "offset": offset},
        )
        assert response.status_code == 200, response.text
        body = response.json()
        items.update({item["id"]: item for item in body["items"]})
        offset += 200
        if offset >= body["total"]:
            return items


def test_console_echeances_et_filtre_expire_bientot(
    client: TestClient,
    db: Session,
    owner_engine: Engine,
    *,
    make_user: MakeUser,
    make_company: MakeCompany,
) -> None:
    headers = _admin_headers(client, db, make_user)
    code = _offer(client, headers)
    today = utcnow().date()

    soon, far, renewed, none = make_company(), make_company(), make_company(), make_company()
    _license(client, headers, soon, code, starts_on=today, ends_on=today + timedelta(days=10))
    _license(
        client,
        headers,
        far,
        code,
        starts_on=today,
        ends_on=today + timedelta(days=200),
        kind="paid",
    )
    end = today + timedelta(days=5)
    _license(client, headers, renewed, code, starts_on=today, ends_on=end, kind="paid")
    _license(
        client,
        headers,
        renewed,
        code,
        starts_on=end,
        ends_on=end + timedelta(days=365),
        kind="paid",
    )
    expired = make_company()
    with owner_engine.begin() as connection:
        connection.execute(
            text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(expired.id)}
        )
        connection.execute(
            text(
                "INSERT INTO commercial_license_periods "
                "(id, tenant_id, offer_code, offer_version, kind, starts_on, ends_on) "
                "VALUES (:id, :tenant, :code, 1, 'paid', :start, :end)"
            ),
            {
                "id": uuid.uuid4(),
                "tenant": expired.id,
                "code": code,
                "start": today - timedelta(days=60),
                "end": today - timedelta(days=3),
            },
        )

    every = _overview(client, headers, expiring=False)
    assert every[str(soon.id)] == {
        "id": str(soon.id),
        "legal_name": every[str(soon.id)]["legal_name"],
        "status": "trial",
        "kind": "trial",
        "last_day": (today + timedelta(days=9)).isoformat(),
        "days_left": 10,
        "expiring": True,
    }
    assert every[str(far.id)]["expiring"] is False
    assert every[str(renewed.id)]["expiring"] is False
    assert every[str(none.id)]["status"] == "none"

    expiring = _overview(client, headers, expiring=True)
    assert str(soon.id) in expiring
    assert expiring[str(expired.id)]["status"] == "expired"
    assert expiring[str(expired.id)]["days_left"] == -3
    for absent in (far, renewed, none):
        assert str(absent.id) not in expiring


def test_console_echeances_reservee_a_la_plateforme(
    client: TestClient, *, make_company: MakeCompany
) -> None:
    company = make_company()
    assert client.get("/api/v1/platform/license-overview").status_code == 401
    response = client.get("/api/v1/platform/license-overview", headers=company.headers)
    assert response.status_code == 403
    assert str(company.id) not in response.text
