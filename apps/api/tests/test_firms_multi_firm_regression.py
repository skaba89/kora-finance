"""Non-régression CAB-2 : un utilisateur présent dans deux cabinets reste isolé."""

from collections.abc import Callable

from fastapi.testclient import TestClient

from tests.conftest import CompanyFixture, UserFixture

MakeCompany = Callable[..., CompanyFixture]
MakeUser = Callable[..., UserFixture]


def test_retrait_d_un_cabinet_preserve_les_acces_du_second(
    client: TestClient, make_user: MakeUser, make_company: MakeCompany
) -> None:
    admin_a, admin_b, worker = make_user(), make_user(), make_user()
    headers_a, headers_b = admin_a.headers(client), admin_b.headers(client)
    worker_headers = worker.headers(client)
    firm_a = client.post("/api/v1/firms", headers=headers_a, json={"name": "Alpha"}).json()
    firm_b = client.post("/api/v1/firms", headers=headers_b, json={"name": "Beta"}).json()
    company_a = make_company(owner=admin_a, firm_id=firm_a["id"])
    company_b = make_company(owner=admin_b, firm_id=firm_b["id"])

    memberships = []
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
        member_id = added.json()["id"]
        memberships.append(member_id)
        assigned = client.post(
            f"/api/v1/firms/{firm['id']}/assignments",
            headers=headers,
            json={"firm_membership_id": member_id, "company_id": str(company.id)},
        )
        assert assigned.status_code == 201, assigned.text

    assert {firm["id"] for firm in client.get("/api/v1/firms", headers=worker_headers).json()} == {
        firm_a["id"],
        firm_b["id"],
    }
    for company in (company_a, company_b):
        response = client.get(f"/api/v1/companies/{company.id}", headers=worker_headers)
        assert response.status_code == 200

    # Un administrateur externe ne peut ni consulter ni révoquer Alpha.
    url_a = f"/api/v1/firms/{firm_a['id']}"
    assert client.get(f"{url_a}/members", headers=headers_b).status_code == 404
    assert (
        client.delete(f"{url_a}/members/{memberships[0]}", headers=headers_b).status_code
        == 404
    )
    assert client.get(f"{url_a}/assignments", headers=headers_b).status_code == 404

    removed = client.delete(f"{url_a}/members/{memberships[0]}", headers=headers_a)
    assert removed.status_code == 204, removed.text
    assert client.get(f"{url_a}/portfolio", headers=worker_headers).status_code == 404
    res_a = client.get(f"/api/v1/companies/{company_a.id}", headers=worker_headers)
    res_b = client.get(f"/api/v1/companies/{company_b.id}", headers=worker_headers)
    assert res_a.status_code == 404
    assert res_b.status_code == 200
    visible = client.get("/api/v1/firms", headers=worker_headers).json()
    assert [firm["id"] for firm in visible] == [firm_b["id"]]

    url_b = f"/api/v1/firms/{firm_b['id']}"
    assignments_b = client.get(f"{url_b}/assignments", headers=headers_b).json()
    assert [row["company_id"] for row in assignments_b] == [str(company_b.id)]
    members_b = client.get(f"{url_b}/members", headers=headers_b).json()
    assert [
        row["id"] for row in members_b if row["role"] == "CABINET_COLLABORATEUR"
    ] == [memberships[1]]
