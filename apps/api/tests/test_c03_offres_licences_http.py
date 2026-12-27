"""C03 : publication d'une offre et première attribution de licence par HTTP.

Jusqu'ici, seules les commandes de recette savaient publier une offre ou ouvrir
une première période : l'administration plateforme ne pouvait pas vendre.
Ces tests prouvent les refus (RBAC, IDOR, validation), l'audit et l'absence
d'effet sur les modules du dossier.
"""

import uuid
from collections.abc import Callable
from datetime import timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from kora.audit.service import verify_chain
from kora.db.tenant import bind_tenant
from kora.models.audit import AuditEvent
from kora.models.common import utcnow
from kora.models.identity import User
from kora.models.licenses import CommercialLicensePeriod
from kora.models.offers import CommercialOfferVersion
from tests.conftest import CompanyFixture, UserFixture

OFFERS = "/api/v1/platform/commercial-offers"
MakeUser = Callable[..., UserFixture]
MakeCompany = Callable[..., CompanyFixture]


def _admins(client: TestClient, db: Session, make_user: MakeUser) -> tuple[Any, Any, uuid.UUID]:
    """Un administrateur actif et des en-têtes d'un administrateur révoqué depuis."""
    admin, revoked = make_user(), make_user()
    db.get_one(User, admin.id).is_platform_admin = True
    db.get_one(User, revoked.id).is_platform_admin = True
    db.commit()
    headers, revoked_headers = admin.headers(client), revoked.headers(client)
    db.get_one(User, revoked.id).is_platform_admin = False
    db.commit()
    return headers, revoked_headers, admin.id


def _code() -> str:
    return f"c03-{uuid.uuid4().hex}"


def test_publication_offre_http_refus_et_validation(
    client: TestClient, db: Session, make_user: MakeUser, make_company: MakeCompany
) -> None:
    company = make_company()
    headers, revoked_headers, _ = _admins(client, db, make_user)
    code = _code()
    body = {"code": code, "version": 1, "modules": ["accounting"]}

    assert client.post(OFFERS, json=body).status_code == 401
    assert client.post(OFFERS, headers=company.headers, json=body).status_code == 403
    assert client.post(OFFERS, headers=revoked_headers, json=body).status_code == 403
    for invalid in (
        {**body, "modules": []},
        {**body, "modules": ["accounting", "accounting"]},
        {**body, "modules": ["inconnu"]},
        {**body, "code": "Majuscules"},
        {**body, "code": "x" * 65},
        {**body, "version": 0},
        {**body, "version": "1"},
        {**body, "active_dossiers": -1},
        {**body, "collaborators": 2_147_483_648},
        # Aucun prix n'est stocké : un champ inconnu est refusé, jamais ignoré.
        {**body, "price": "350000"},
        # Module non livré, puis prérequis absent : règles du catalogue.
        {**body, "modules": ["ocr"]},
        {**body, "modules": ["ai"]},
    ):
        response = client.post(OFFERS, headers=headers, json=invalid)
        assert response.status_code == 422, (invalid, response.text)
    bind_tenant(db, None)
    assert (
        db.scalar(select(CommercialOfferVersion).where(CommercialOfferVersion.code == code)) is None
    )


def test_publication_offre_http_creee_listee_auditee_et_immuable(
    client: TestClient, db: Session, make_user: MakeUser
) -> None:
    headers, _, admin_id = _admins(client, db, make_user)
    code = _code()
    body = {
        "code": code,
        "version": 1,
        "modules": ["ai", "accounting"],
        "active_dossiers": 10,
        "collaborators": 0,
    }

    response = client.post(OFFERS, headers=headers, json=body)
    assert response.status_code == 201, response.text
    assert response.json() == {
        "code": code,
        "version": 1,
        "modules": ["accounting", "ai"],
        "active_dossiers": 10,
        "collaborators": 0,
    }
    listed = [row for row in client.get(OFFERS, headers=headers).json() if row["code"] == code]
    assert listed == [response.json()]
    # Version immuable : republier la même version est un conflit, sans écrasement.
    changed = {**body, "active_dossiers": 99}
    assert client.post(OFFERS, headers=headers, json=changed).status_code == 409
    bind_tenant(db, None)
    assert db.get_one(CommercialOfferVersion, (code, 1)).active_dossiers == 10
    # Plafonds absents = illimités ; version suivante acceptée.
    following = client.post(
        OFFERS, headers=headers, json={"code": code, "version": 2, "modules": ["sales"]}
    )
    assert following.status_code == 201, following.text
    assert following.json()["active_dossiers"] is None
    assert following.json()["collaborators"] is None

    event = db.scalar(
        select(AuditEvent).where(
            AuditEvent.tenant_id.is_(None),
            AuditEvent.action == "commercial.offer_published",
            AuditEvent.entity_id == f"{code}:1",
        )
    )
    assert event is not None
    assert event.actor_user_id == admin_id
    assert event.payload["modules"] == ["accounting", "ai"]
    db.rollback()


def _publish(client: TestClient, headers: dict[str, str]) -> str:
    code = _code()
    response = client.post(
        OFFERS, headers=headers, json={"code": code, "version": 1, "modules": ["accounting"]}
    )
    assert response.status_code == 201, response.text
    return code


def _licenses_url(company_id: uuid.UUID | str) -> str:
    return f"/api/v1/platform/module-clients/{company_id}/licenses"


def _periods(owner_engine: Engine, company_id: uuid.UUID) -> list[tuple[str, str]]:
    with Session(owner_engine) as owner:
        bind_tenant(owner, company_id)
        rows = owner.scalars(
            select(CommercialLicensePeriod)
            .where(CommercialLicensePeriod.tenant_id == company_id)
            .order_by(CommercialLicensePeriod.starts_on)
        )
        return [(row.kind, row.starts_on.isoformat()) for row in rows]


def test_attribution_licence_http_refus_rbac_idor_et_validation(
    client: TestClient,
    db: Session,
    owner_engine: Engine,
    make_user: MakeUser,
    make_company: MakeCompany,
) -> None:
    company, other = make_company(), make_company()
    headers, revoked_headers, _ = _admins(client, db, make_user)
    code = _publish(client, headers)
    today = utcnow().date()
    body = {
        "offer_code": code,
        "offer_version": 1,
        "kind": "trial",
        "starts_on": today.isoformat(),
        "ends_on": (today + timedelta(days=30)).isoformat(),
        "reason": "Essai demandé par le client",
    }
    target = _licenses_url(company.id)

    assert client.post(target, json=body).status_code == 401
    # Le dirigeant du dossier ne s'attribue pas lui-même une licence.
    assert client.post(target, headers=company.headers, json=body).status_code == 403
    assert client.post(target, headers=other.headers, json=body).status_code == 403
    assert client.post(target, headers=revoked_headers, json=body).status_code == 403
    assert client.post(_licenses_url(uuid.uuid4()), headers=headers, json=body).status_code == 404
    unpublished = {**body, "offer_version": 2}
    assert client.post(target, headers=headers, json=unpublished).status_code == 404
    for invalid in (
        {**body, "starts_on": (today - timedelta(days=1)).isoformat()},
        {**body, "ends_on": body["starts_on"]},
        {**body, "ends_on": 2272147200},
        {**body, "starts_on": "2029-02-30"},
        {**body, "kind": "free"},
        {**body, "reason": " "},
        {key: value for key, value in body.items() if key != "reason"},
        {**body, "paid": True},
        {**body, "tenant_id": str(other.id)},
    ):
        response = client.post(target, headers=headers, json=invalid)
        assert response.status_code == 422, (invalid, response.text)
    assert _periods(owner_engine, company.id) == []
    assert _periods(owner_engine, other.id) == []


def test_attribution_licence_http_creee_auditee_sans_effet_sur_les_modules(
    client: TestClient,
    db: Session,
    owner_engine: Engine,
    make_user: MakeUser,
    make_company: MakeCompany,
) -> None:
    company, other = make_company(), make_company()
    headers, _, admin_id = _admins(client, db, make_user)
    code = _publish(client, headers)
    modules_url = f"/api/v1/platform/module-clients/{company.id}/modules"
    modules_before = client.get(modules_url, headers=headers).json()
    today = utcnow().date()
    body = {
        "offer_code": code,
        "offer_version": 1,
        "kind": "trial",
        "starts_on": today.isoformat(),
        "ends_on": (today + timedelta(days=30)).isoformat(),
        "reason": "Essai demandé par le client",
    }

    response = client.post(_licenses_url(company.id), headers=headers, json=body)
    assert response.status_code == 201, response.text
    created = response.json()
    assert created["kind"] == "trial"
    assert created["status"] == "trial"
    assert created["suspended"] is False
    assert created["starts_on"] == body["starts_on"]
    assert created["ends_on"] == body["ends_on"]
    # Double envoi : la contrainte anti-chevauchement refuse, sans seconde période.
    assert client.post(_licenses_url(company.id), headers=headers, json=body).status_code == 409
    assert _periods(owner_engine, company.id) == [("trial", body["starts_on"])]
    assert _periods(owner_engine, other.id) == []
    # Période payée adjacente : acceptée, l'essai reste intact.
    paid = {
        **body,
        "kind": "paid",
        "starts_on": body["ends_on"],
        "ends_on": (today + timedelta(days=395)).isoformat(),
        "reason": "Contrat annuel signé",
    }
    second = client.post(_licenses_url(company.id), headers=headers, json=paid)
    assert second.status_code == 201, second.text
    assert second.json()["status"] == "scheduled"

    listed = client.get(
        _licenses_url(company.id), headers=headers, params={"as_of": today.isoformat()}
    ).json()
    assert [row["id"] for row in listed] == [created["id"], second.json()["id"]]
    # Aucune activation implicite : les modules du dossier sont inchangés.
    assert client.get(modules_url, headers=headers).json() == modules_before

    bind_tenant(db, company.id)
    actions = {
        event.action: event
        for event in db.scalars(select(AuditEvent).where(AuditEvent.entity_id == created["id"]))
    }
    assert set(actions) == {"commercial.license_assigned", "commercial.license_created"}
    assert actions["commercial.license_created"].actor_user_id == admin_id
    assert actions["commercial.license_created"].payload == {
        "reason": "Essai demandé par le client"
    }
    assert verify_chain(db).ok
    db.rollback()
