"""L15b : demandes de démonstration — formulaire public et suivi plateforme."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest
import time_machine
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from kora.core.config import get_settings
from kora.core.redis import get_redis
from kora.models.audit import AuditEvent
from kora.models.identity import User
from kora.models.prospects import DemoRequest
from tests.conftest import UserFixture

URL = "/api/v1/demo-requests"
BODY: dict[str, Any] = {
    "full_name": "Mariama Diallo",
    "company": "Diallo Négoce SARL",
    "job_title": "Directrice financière",
    "email": "Mariama.Diallo@exemple.gn",
    "phone": "+224 620 00 00 00",
    "sector": "commerce",
    "company_size": "10-49",
    "need": "Comptabilité SYSCOHADA et suivi de trésorerie.",
    "locale": "fr",
    "consent": True,
}


def _requests(db: Session, email: str) -> list[DemoRequest]:
    db.expire_all()
    return list(db.scalars(select(DemoRequest).where(DemoRequest.email == email)))


def _unique(prefix: str = "prospect") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8]}@exemple.gn"


def test_demande_enregistree_auditee_et_accuse_sans_donnee_saisie(
    client: TestClient, db: Session, mailbox: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "sales_email", "ventes@dsig.test")
    email = _unique()
    response = client.post(URL, json={**BODY, "email": email.upper()})
    assert response.status_code == 202, response.text
    [stored] = _requests(db, email)
    assert stored.status == "NEW"
    assert stored.company == "Diallo Négoce SARL"
    assert stored.consent_at is not None
    event = db.scalars(
        select(AuditEvent).where(
            AuditEvent.action == "demo_request.received", AuditEvent.entity_id == str(stored.id)
        )
    ).one()
    assert event.tenant_id is None
    assert event.payload == {"sector": "commerce", "size": "10-49"}  # aucune donnée personnelle

    ack = mailbox.last_to(email)
    # L'accusé ne contient rien de saisi : pas de nom, d'entreprise ni de besoin.
    for typed in ("Mariama", "Diallo", "SYSCOHADA", "Négoce"):
        assert typed not in ack.text
        assert typed not in ack.html
    internal = mailbox.last_to("ventes@dsig.test")
    assert "Diallo Négoce SARL" in internal.subject
    assert "Comptabilité SYSCOHADA" in internal.text


def test_notification_interne_echappe_le_html(
    client: TestClient, mailbox: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "sales_email", "ventes@dsig.test")
    body = {**BODY, "email": _unique(), "company": "<script>alert(1)</script> SARL"}
    assert client.post(URL, json=body).status_code == 202
    internal = mailbox.last_to("ventes@dsig.test")
    assert "<script>" not in internal.html
    assert "&lt;script&gt;" in internal.html


def test_sans_adresse_commerciale_la_demande_est_conservee_sans_notification(
    client: TestClient, db: Session, mailbox: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "sales_email", None)
    email = _unique()
    assert client.post(URL, json={**BODY, "email": email}).status_code == 202
    assert len(_requests(db, email)) == 1
    assert [m.to for m in mailbox.deliver() if m.to != email] == []


def test_champ_piege_ignore_silencieusement(client: TestClient, db: Session) -> None:
    email = _unique("robot")
    response = client.post(URL, json={**BODY, "email": email, "website": "https://spam.test"})
    assert response.status_code == 202
    assert _requests(db, email) == []


@pytest.mark.parametrize(
    "changes",
    [
        {"consent": False},
        {"email": "pas-une-adresse"},
        {"sector": "casino"},
        {"company_size": "1000"},
        {"full_name": ""},
        {"phone": "<b>06</b>"},
        {"need": "x" * 2001},
        {"inconnu": "champ"},
    ],
)
def test_donnees_invalides_refusees(
    client: TestClient, db: Session, changes: dict[str, Any]
) -> None:
    email = _unique()
    body = {**BODY, "email": email, **changes}
    response = client.post(URL, json=body)
    assert response.status_code == 422, (changes, response.text)
    assert _requests(db, email) == []


def test_accuse_de_reception_borne_par_adresse(
    client: TestClient, db: Session, mailbox: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "demo_acknowledgements_per_email_per_day", 2)
    monkeypatch.setattr(get_settings(), "demo_requests_per_minute", 100)
    email = _unique()
    for _ in range(4):
        assert client.post(URL, json={**BODY, "email": email}).status_code == 202
    assert len(_requests(db, email)) == 4
    assert len([m for m in mailbox.deliver() if m.to == email]) == 2


def test_limitation_de_debit_par_ip(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "demo_requests_per_minute", 2)
    get_redis().flushdb()
    with time_machine.travel(datetime.now(UTC).replace(second=30, microsecond=0)):
        statuses = [
            client.post(URL, json={**BODY, "email": _unique()}).status_code for _ in range(3)
        ]
    assert statuses == [202, 202, 429]


def test_suivi_reserve_a_la_plateforme(
    client: TestClient, db: Session, make_user: Callable[..., UserFixture]
) -> None:
    email = _unique()
    assert client.post(URL, json={**BODY, "email": email}).status_code == 202
    [stored] = _requests(db, email)

    ordinary = make_user()
    assert (
        client.get("/api/v1/platform/demo-requests", headers=ordinary.headers(client)).status_code
        == 403
    )
    assert (
        client.put(
            f"/api/v1/platform/demo-requests/{stored.id}/status",
            headers=ordinary.headers(client),
            json={"status": "CLOSED"},
        ).status_code
        == 403
    )
    assert client.get("/api/v1/platform/demo-requests").status_code == 401

    admin = make_user()
    db.get_one(User, admin.id).is_platform_admin = True
    db.commit()
    headers = admin.headers(client)
    page = client.get("/api/v1/platform/demo-requests", headers=headers, params={"status": "NEW"})
    assert page.status_code == 200, page.text
    assert email in [item["email"] for item in page.json()["items"]]

    updated = client.put(
        f"/api/v1/platform/demo-requests/{stored.id}/status",
        headers=headers,
        json={"status": "CONTACTED"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["status"] == "CONTACTED"
    event = db.scalars(
        select(AuditEvent).where(
            AuditEvent.action == "demo_request.status_changed",
            AuditEvent.entity_id == str(stored.id),
        )
    ).one()
    assert event.actor_user_id == admin.id
    assert event.payload == {"from": "NEW", "to": "CONTACTED"}
    unknown = client.put(
        f"/api/v1/platform/demo-requests/{uuid.uuid4()}/status",
        headers=headers,
        json={"status": "CLOSED"},
    )
    assert unknown.status_code == 404


def test_le_runtime_ne_peut_pas_supprimer_une_demande(client: TestClient, db: Session) -> None:
    email = _unique()
    assert client.post(URL, json={**BODY, "email": email}).status_code == 202
    with pytest.raises(ProgrammingError, match="permission denied"):
        db.execute(delete(DemoRequest).where(DemoRequest.email == email))
    db.rollback()
