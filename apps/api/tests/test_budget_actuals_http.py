from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.accounting.budget_creation import create_budget
from kora.db.tenant import bind_tenant
from kora.models.accounting import Account
from kora.models.identity import User
from kora.models.organization import FiscalYear
from tests.conftest import CompanyFixture
from tests.ledger_helpers import Ledger


def test_budget_http(
    db: Session, client: TestClient, make_company: Callable[..., CompanyFixture]
) -> None:
    mine, other = make_company(), make_company()
    ledger = Ledger(client, mine)
    bind_tenant(db, mine.id)
    year = db.scalars(select(FiscalYear.id).where(FiscalYear.tenant_id == mine.id)).one()
    account_id = db.scalars(
        select(Account.id).where(Account.tenant_id == mine.id, Account.number == "601")
    ).one()
    user = db.get_one(User, mine.owner.id)
    create_budget(db, user, mine.id, fiscal_year_id=year, account_id=account_id, amount=100)
    db.commit()
    ledger.posted([("601", 120, 0), ("571", 0, 120)], journal="AC")
    ledger.create([("601", 50, 0), ("571", 0, 50)], journal="AC")
    path = f"{ledger.base}/budget-actuals"
    params = {"fiscal_year_id": str(year)}
    response = client.get(path, headers=mine.headers, params=params)
    assert response.status_code == 200, response.text
    # V07d : réponse étendue (identifiant, révision, prorata, rythme) ; champs
    # historiques inchangés.
    [row] = response.json()
    assert {
        k: row[k] for k in ("account_id", "number", "budget", "actual", "remaining", "exceeded")
    } == {
        "account_id": str(account_id),
        "number": "601",
        "budget": "100",
        "actual": "120",
        "remaining": "-20",
        "exceeded": True,
    }
    assert row["revision"] == 0
    assert row["pace"] == "exceeded"
    assert client.get(path, headers=other.headers, params=params).status_code == 404
    assert client.get(path, params=params).status_code == 401
