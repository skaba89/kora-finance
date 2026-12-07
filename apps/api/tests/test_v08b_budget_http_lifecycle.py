from collections.abc import Callable

from fastapi.testclient import TestClient

from tests.conftest import CompanyFixture
from tests.ledger_helpers import Ledger, account_id


def test_budget_creation_http_then_actuals(
    client: TestClient, make_company: Callable[..., CompanyFixture]
) -> None:
    mine, other = make_company(), make_company()
    ledger = Ledger(client, mine)
    headers = mine.headers
    years = client.get(f"{ledger.base}/fiscal-years", headers=headers)
    assert years.status_code == 200
    year = years.json()[0]["id"]
    account = account_id(client, ledger.base, headers, "601")
    body = {"fiscal_year_id": year, "account_id": account, "amount": "1000"}
    path = f"{ledger.base}/budgets"
    assert client.post(path, headers=other.headers, json=body).status_code == 404
    assert client.post(path, json=body).status_code == 401
    created = client.post(path, headers=headers, json=body)
    assert created.status_code == 201, created.text
    duplicate = client.post(path, headers=headers, json=body)
    assert duplicate.status_code == 409, duplicate.text
    ledger.posted([("601", 1200, 0), ("571", 0, 1200)], journal="AC")
    response = client.get(
        f"{ledger.base}/budget-actuals", headers=headers, params={"fiscal_year_id": year}
    )
    assert response.status_code == 200, response.text
    # V07d : réponse étendue (identifiant, révision, prorata, rythme) ; champs
    # historiques inchangés.
    [row] = response.json()
    assert {
        k: row[k] for k in ("account_id", "number", "budget", "actual", "remaining", "exceeded")
    } == {
        "account_id": account,
        "number": "601",
        "budget": "1000",
        "actual": "1200",
        "remaining": "-200",
        "exceeded": True,
    }
    assert row["revision"] == 0
    assert row["pace"] == "exceeded"
