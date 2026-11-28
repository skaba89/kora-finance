"""CAB-2 : consultation et retrait ciblé des affectations entre cabinets."""

import uuid
from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.db.tenant import bind_tenant
from kora.models.audit import AuditEvent
from tests.conftest import CompanyFixture, UserFixture

MakeUser = Callable[..., UserFixture]
MakeCompany = Callable[..., CompanyFixture]


def test_liste_et_retrait_cible_ne_supprime_pas_le_membre(
    client: TestClient, db: Session, make_user: MakeUser, make_company: MakeCompany
) -> None:
    admin, collaborator = make_user(), make_user()
    headers = admin.headers(client)
    firm = client.post("/api/v1/firms", headers=headers, json={"name": "Cabinet A"}).json()
    first = make_company(owner=admin, firm_id=firm["id"])
    second = make_company(owner=admin, firm_id=firm["id"])
    joined = client.post(
        f"/api/v1/firms/{firm['id']}/members",
        headers=headers,
        json={"email": collaborator.email, "role": "CABINET_COLLABORATEUR"},
    )
    assert joined.status_code == 201
    membership_id = joined.json()["id"]
    url = f"/api/v1/firms/{firm['id']}/assignments"
    created = []
    for company in (first, second):
        response = client.post(
            url,
            headers=headers,
            json={"firm_membership_id": membership_id, "company_id": str(company.id)},
        )
        assert response.status_code == 201, response.text
        created.append(response.json()["id"])

    listing = client.get(url, headers=headers)
    assert listing.status_code == 200
    rows = listing.json()
    assert {row["id"] for row in rows} == set(created)
    assert all(
        set(row)
        == {
            "id",
            "firm_membership_id",
            "company_id",
            "user_id",
            "full_name",
            "email",
            "company_legal_name",
        }
        for row in rows
    )

    worker_headers = collaborator.headers(client)
    assert client.get(f"/api/v1/companies/{first.id}", headers=worker_headers).status_code == 200
    assert client.get(f"/api/v1/companies/{second.id}", headers=worker_headers).status_code == 200

    deleted = client.delete(f"{url}/{created[0]}", headers=headers)
    assert deleted.status_code == 204, deleted.text
    assert deleted.content == b""
    assert client.delete(f"{url}/{created[0]}", headers=headers).status_code == 404
    assert client.get(f"/api/v1/companies/{first.id}", headers=worker_headers).status_code == 404
    assert client.get(
        f"/api/v1/companies/{second.id}", headers=worker_headers
    ).status_code == 200
    assert len(client.get(url, headers=headers).json()) == 1
    assert (
        client.get(f"/api/v1/firms/{firm['id']}/portfolio", headers=worker_headers).status_code
        == 200
    )
    assert client.get(f"/api/v1/firms/{firm['id']}/members", headers=headers).status_code == 200
    bind_tenant(db, second.id)
    # L'événement de retrait est rattaché au dossier retiré, pas au second.
    assert (
        db.scalar(select(AuditEvent).where(AuditEvent.action == "firm.collaborator_unassigned"))
        is None
    )
    bind_tenant(db, first.id)
    event = db.scalar(select(AuditEvent).where(AuditEvent.action == "firm.collaborator_unassigned"))
    assert event is not None
    assert event.payload["user_id"] == str(collaborator.id)


def test_refus_inter_cabinets_et_non_admin(
    client: TestClient, make_user: MakeUser, make_company: MakeCompany
) -> None:
    admin_a, admin_b, worker = make_user(), make_user(), make_user()
    headers_a, headers_b = admin_a.headers(client), admin_b.headers(client)
    firm_a = client.post("/api/v1/firms", headers=headers_a, json={"name": "A"}).json()
    firm_b = client.post("/api/v1/firms", headers=headers_b, json={"name": "B"}).json()
    company = make_company(owner=admin_a, firm_id=firm_a["id"])
    joined = client.post(
        f"/api/v1/firms/{firm_a['id']}/members",
        headers=headers_a,
        json={"email": worker.email, "role": "CABINET_COLLABORATEUR"},
    )
    assert joined.status_code == 201
    assignment = client.post(
        f"/api/v1/firms/{firm_a['id']}/assignments",
        headers=headers_a,
        json={"firm_membership_id": joined.json()["id"], "company_id": str(company.id)},
    )
    assert assignment.status_code == 201
    aid = assignment.json()["id"]
    url_a = f"/api/v1/firms/{firm_a['id']}/assignments"
    url_b = f"/api/v1/firms/{firm_b['id']}/assignments"

    assert client.get(url_a, headers=headers_b).status_code == 404
    assert client.get(url_a, headers=worker.headers(client)).status_code == 403
    assert client.delete(f"{url_a}/{aid}", headers=headers_b).status_code == 404
    assert client.delete(f"{url_b}/{aid}", headers=headers_b).status_code == 404
    assert client.delete(f"{url_a}/{aid}", headers=worker.headers(client)).status_code == 403
    assert client.delete(f"{url_a}/{uuid.uuid4()}", headers=headers_a).status_code == 404
    # Les tentatives refusées ne doivent pas avoir supprimé l'affectation.
    assert [row["id"] for row in client.get(url_a, headers=headers_a).json()] == [aid]
