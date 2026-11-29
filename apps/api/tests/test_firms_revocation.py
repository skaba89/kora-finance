"""Révocation CAB-2 : suppression immédiate des accès, isolation et audit."""

import uuid
from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.db.tenant import bind_tenant
from kora.models.audit import AuditEvent
from kora.models.identity import FirmAssignment, FirmMembership
from tests.conftest import CompanyFixture, UserFixture

MakeCompany = Callable[..., CompanyFixture]
MakeUser = Callable[..., UserFixture]


def test_revocation_retirer_tous_les_acces_et_preserver_l_audit(
    client: TestClient, db: Session, make_user: MakeUser, make_company: MakeCompany
) -> None:
    admin, worker = make_user(), make_user()
    headers = admin.headers(client)
    firm = client.post("/api/v1/firms", headers=headers, json={"name": "Alpha"}).json()
    company_a = make_company(owner=admin, firm_id=firm["id"])
    company_b = make_company(owner=admin, firm_id=firm["id"])
    member = client.post(
        f"/api/v1/firms/{firm['id']}/members",
        headers=headers,
        json={"email": worker.email, "role": "CABINET_COLLABORATEUR"},
    )
    assert member.status_code == 201, member.text
    member_id = member.json()["id"]
    for company in (company_a, company_b):
        assigned = client.post(
            f"/api/v1/firms/{firm['id']}/assignments",
            headers=headers,
            json={"firm_membership_id": member_id, "company_id": str(company.id)},
        )
        assert assigned.status_code == 201, assigned.text

    worker_headers = worker.headers(client)
    for company in (company_a, company_b):
        assert (
            client.get(f"/api/v1/companies/{company.id}", headers=worker_headers).status_code == 200
        )

    url = f"/api/v1/firms/{firm['id']}/members/{member_id}"
    revoked = client.delete(url, headers=headers)
    assert revoked.status_code == 204, revoked.text
    assert revoked.content == b""
    assert client.delete(url, headers=headers).status_code == 404
    for company in (company_a, company_b):
        assert (
            client.get(f"/api/v1/companies/{company.id}", headers=worker_headers).status_code == 404
        )
    assert (
        client.get(f"/api/v1/firms/{firm['id']}/portfolio", headers=worker_headers).status_code
        == 404
    )

    bind_tenant(db, None)
    assert (
        db.scalar(select(FirmMembership.id).where(FirmMembership.id == uuid.UUID(member_id)))
        is None
    )
    assert (
        db.scalars(
            select(FirmAssignment).where(FirmAssignment.firm_membership_id == uuid.UUID(member_id))
        ).all()
        == []
    )
    # Le journal plateforme est partagé par tous les tests de la session : viser
    # l'événement de CE cabinet, sinon une révocation d'un test antérieur (#235)
    # serait lue à la place.
    audit = db.scalar(
        select(AuditEvent).where(
            AuditEvent.action == "firm.collaborator_revoked",
            AuditEvent.entity_id == firm["id"],
        )
    )
    assert audit is not None
    assert audit.payload["user_id"] == str(worker.id)
    assert audit.payload["membership_id"] == member_id


def test_revocation_refuse_admin_et_exterieurs(client: TestClient, make_user: MakeUser) -> None:
    admin, other_admin, worker = make_user(), make_user(), make_user()
    headers = admin.headers(client)
    firm = client.post("/api/v1/firms", headers=headers, json={"name": "Alpha"}).json()
    other_headers = other_admin.headers(client)
    other_firm = client.post("/api/v1/firms", headers=other_headers, json={"name": "Beta"}).json()
    member = client.post(
        f"/api/v1/firms/{firm['id']}/members",
        headers=headers,
        json={"email": worker.email, "role": "CABINET_COLLABORATEUR"},
    )
    assert member.status_code == 201, member.text
    member_id = member.json()["id"]
    url = f"/api/v1/firms/{firm['id']}/members/{member_id}"
    assert client.delete(url, headers=other_headers).status_code == 404
    assert client.delete(url, headers=worker.headers(client)).status_code == 403
    assert (
        client.delete(
            f"/api/v1/firms/{other_firm['id']}/members/{member_id}",
            headers=other_headers,
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"/api/v1/firms/{firm['id']}/members/{uuid.uuid4()}", headers=headers
        ).status_code
        == 404
    )

    members = client.get(f"/api/v1/firms/{firm['id']}/members", headers=headers).json()
    admin_id = next(row["id"] for row in members if row["role"] == "CABINET_ADMIN")
    assert (
        client.delete(f"/api/v1/firms/{firm['id']}/members/{admin_id}", headers=headers).status_code
        == 422
    )
    # Aucun des refus précédents ne supprime le collaborateur.
    assert client.delete(url, headers=headers).status_code == 204


def test_revocation_effective_apres_renouvellement_de_session(
    client: TestClient, make_user: MakeUser, make_company: MakeCompany
) -> None:
    """Un jeton émis après la révocation ne ressuscite aucun accès du cabinet quitté.

    Complément de la non-régression multi-cabinets (#235) : le renouvellement de
    session ne recharge pas les droits du cabinet quitté ; seul le cabinet
    restant demeure visible, avec son affectation intacte.
    """
    admin_a, admin_b, worker = make_user(), make_user(), make_user()
    headers_a, headers_b = admin_a.headers(client), admin_b.headers(client)
    firm_a = client.post("/api/v1/firms", headers=headers_a, json={"name": "Alpha"}).json()
    firm_b = client.post("/api/v1/firms", headers=headers_b, json={"name": "Beta"}).json()
    company_a = make_company(owner=admin_a, firm_id=firm_a["id"])
    company_b = make_company(owner=admin_b, firm_id=firm_b["id"])
    membership_ids = []
    for firm, headers, company in (
        (firm_a, headers_a, company_a),
        (firm_b, headers_b, company_b),
    ):
        added = client.post(
            f"/api/v1/firms/{firm['id']}/members",
            headers=headers,
            json={"email": worker.email, "role": "CABINET_COLLABORATEUR"},
        )
        assert added.status_code == 201, added.text
        membership_ids.append(added.json()["id"])
        assigned = client.post(
            f"/api/v1/firms/{firm['id']}/assignments",
            headers=headers,
            json={"firm_membership_id": added.json()["id"], "company_id": str(company.id)},
        )
        assert assigned.status_code == 201, assigned.text

    revoked = client.delete(
        f"/api/v1/firms/{firm_a['id']}/members/{membership_ids[0]}", headers=headers_a
    )
    assert revoked.status_code == 204, revoked.text

    # Session renouvelée : jeton émis APRÈS la révocation.
    fresh = worker.headers(client)
    assert client.get(f"/api/v1/companies/{company_a.id}", headers=fresh).status_code == 404
    assert client.get(f"/api/v1/companies/{company_b.id}", headers=fresh).status_code == 200
    assert client.get(f"/api/v1/firms/{firm_a['id']}/portfolio", headers=fresh).status_code == 404
    portfolio_b = client.get(f"/api/v1/firms/{firm_b['id']}/portfolio", headers=fresh)
    assert portfolio_b.status_code == 200, portfolio_b.text
    assert [row["id"] for row in portfolio_b.json()] == [str(company_b.id)]
    assert [row["id"] for row in client.get("/api/v1/firms", headers=fresh).json()] == [
        firm_b["id"]
    ]

    # Le cabinet quitté ne conserve ni membre parti ni affectation résiduelle.
    members_a = client.get(f"/api/v1/firms/{firm_a['id']}/members", headers=headers_a).json()
    assert [row["role"] for row in members_a] == ["CABINET_ADMIN"]
    assert client.get(f"/api/v1/firms/{firm_a['id']}/assignments", headers=headers_a).json() == []
