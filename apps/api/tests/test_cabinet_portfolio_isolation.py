"""Recette du portefeuille cabinet : accès limité aux affectations réelles."""

from collections.abc import Callable

from fastapi.testclient import TestClient

from tests.conftest import CompanyFixture, UserFixture


def test_portefeuille_cabinet_isole(
    client: TestClient,
    make_user: Callable[..., UserFixture],
    make_company: Callable[..., CompanyFixture],
) -> None:
    admin = make_user()
    member = make_user()
    outsider = make_user()
    headers = admin.headers(client)
    created = client.post("/api/v1/firms", headers=headers, json={"name": "Cabinet recette"})
    assert created.status_code == 201, created.text
    firm_id = created.json()["id"]
    base = f"/api/v1/firms/{firm_id}"
    first = make_company(owner=admin, firm_id=firm_id)
    second = make_company(owner=admin, firm_id=firm_id)
    foreign = make_company()
    added = client.post(
        f"{base}/members",
        headers=headers,
        json={"email": member.email, "role": "CABINET_COLLABORATEUR"},
    )
    assert added.status_code == 201, added.text
    membership_id = added.json()["id"]
    member_headers = member.headers(client)

    portfolio = client.get(f"{base}/portfolio", headers=headers)
    assert portfolio.status_code == 200, portfolio.text
    assert {row["id"] for row in portfolio.json()} == {str(first.id), str(second.id)}
    assert client.get(f"{base}/portfolio", headers=outsider.headers(client)).status_code == 404

    empty = client.get(f"{base}/portfolio", headers=member_headers)
    assert empty.status_code == 200, empty.text
    assert empty.json() == []
    invalid = client.post(
        f"{base}/assignments",
        headers=headers,
        json={"firm_membership_id": membership_id, "company_id": str(foreign.id)},
    )
    assert invalid.status_code == 404, invalid.text
    assigned = client.post(
        f"{base}/assignments",
        headers=headers,
        json={"firm_membership_id": membership_id, "company_id": str(first.id)},
    )
    assert assigned.status_code == 201, assigned.text
    visible = client.get(f"{base}/portfolio", headers=member_headers)
    assert visible.status_code == 200, visible.text
    assert [row["id"] for row in visible.json()] == [str(first.id)]
    assignment_id = assigned.json()["id"]
    revoked = client.delete(f"{base}/assignments/{assignment_id}", headers=headers)
    assert revoked.status_code == 204, revoked.text
    after = client.get(f"{base}/portfolio", headers=member_headers)
    assert after.status_code == 200, after.text
    assert after.json() == []
