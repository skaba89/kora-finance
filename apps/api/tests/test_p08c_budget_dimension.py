"""P08-C : catalogue de dimensions budgétaires, HTTP, isolation et RBAC."""

from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.accounting.budget_dimension import BudgetDimensionKind
from kora.db.tenant import bind_tenant
from kora.models.audit import AuditEvent
from kora.models.budgets import BudgetDimension, ExpenseBudget
from kora.models.identity import User
from kora.tenancy.module_admin import bind_module_client
from kora.tenancy.module_config import set_module_override
from kora.tenancy.modules import Module
from tests.conftest import CompanyFixture, UserFixture
from tests.ledger_helpers import Ledger, account_id

MakeCompany = Callable[..., CompanyFixture]
MakeUser = Callable[..., UserFixture]


@pytest.fixture
def enable_budgets(db: Session, make_user: MakeUser) -> Callable[[CompanyFixture], None]:
    admin = make_user()
    db.get_one(User, admin.id).is_platform_admin = True
    db.commit()

    def _enable(company: CompanyFixture) -> None:
        bind_tenant(db, None)
        bind_module_client(db, admin.id, company.id)
        set_module_override(
            db,
            company.id,
            actor_id=admin.id,
            module=Module.ANALYTICS,
            enabled=True,
            expected_revision=0,
        )
        set_module_override(
            db,
            company.id,
            actor_id=admin.id,
            module=Module.BUDGETS,
            enabled=True,
            expected_revision=0,
        )
        db.commit()

    return _enable


def _url(company: CompanyFixture, suffix: str = "") -> str:
    return f"/api/v1/companies/{company.id}/budgets/dimensions{suffix}"


def test_creation_normalise_le_code_et_audite(
    client: TestClient,
    db: Session,
    make_company: MakeCompany,
    enable_budgets: Callable[[CompanyFixture], None],
) -> None:
    company = make_company()
    enable_budgets(company)
    created = client.post(
        _url(company),
        headers=company.headers,
        json={"kind": "project", "code": " alpha ", "label": "Projet Alpha"},
    )
    assert created.status_code == 201, created.text
    dimension_id = created.json()["id"]
    listed = client.get(_url(company), headers=company.headers)
    assert listed.status_code == 200
    items = listed.json()["items"]
    assert len(items) == 1
    assert items[0] == {
        "id": dimension_id,
        "kind": "project",
        "code": "ALPHA",
        "label": "Projet Alpha",
        "is_active": True,
    }
    assert (
        client.post(
            _url(company),
            headers=company.headers,
            json={"kind": "project", "code": "ALPHA", "label": "Autre"},
        ).status_code
        == 409
    )
    # Même code autorisé sur une autre nature.
    other_kind = client.post(
        _url(company),
        headers=company.headers,
        json={"kind": "department", "code": "ALPHA", "label": "Département Alpha"},
    )
    assert other_kind.status_code == 201, other_kind.text
    assert (
        client.post(
            _url(company),
            headers=company.headers,
            json={"kind": "site", "code": " ", "label": "Vide"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            _url(company),
            headers=company.headers,
            json={"kind": "centre", "code": "X", "label": "Inconnu"},
        ).status_code
        == 422
    )
    filtered = client.get(_url(company), headers=company.headers, params={"kind": "department"})
    assert filtered.status_code == 200
    assert filtered.json()["items"][0]["kind"] == "department"
    bind_tenant(db, company.id)
    assert db.get_one(BudgetDimension, dimension_id).code == "ALPHA"
    assert db.scalars(
        select(AuditEvent).where(
            AuditEvent.tenant_id == company.id,
            AuditEvent.action == "budget_dimension.created",
            AuditEvent.entity_id == dimension_id,
        )
    ).one().payload == {
        "kind": "project",
        "code": "ALPHA",
        "label": "Projet Alpha",
    }
    assert set(BudgetDimensionKind) == {
        BudgetDimensionKind.PROJECT,
        BudgetDimensionKind.DEPARTMENT,
        BudgetDimensionKind.SITE,
    }


def test_isolation_entre_dossiers(
    client: TestClient,
    make_company: MakeCompany,
    enable_budgets: Callable[[CompanyFixture], None],
) -> None:
    mine, other = make_company(), make_company()
    enable_budgets(mine)
    enable_budgets(other)
    assert (
        client.post(
            _url(mine),
            headers=mine.headers,
            json={"kind": "site", "code": "CONAKRY", "label": "Conakry"},
        ).status_code
        == 201
    )
    assert client.get(_url(mine), headers=other.headers).status_code == 404
    assert (
        client.post(
            _url(mine),
            headers=other.headers,
            json={"kind": "site", "code": "INTRUS", "label": "Intrus"},
        ).status_code
        == 404
    )
    assert client.get(_url(mine), headers=mine.headers).json()["items"][0]["code"] == "CONAKRY"


def test_lecteur_lit_mais_ne_cree_pas(
    client: TestClient,
    make_company: MakeCompany,
    make_user: MakeUser,
    enable_budgets: Callable[[CompanyFixture], None],
) -> None:
    company = make_company()
    enable_budgets(company)
    assert (
        client.post(
            _url(company),
            headers=company.headers,
            json={"kind": "department", "code": "FIN", "label": "Finance"},
        ).status_code
        == 201
    )
    lecteur = make_user()
    invite = client.post(
        f"/api/v1/companies/{company.id}/members",
        headers=company.headers,
        json={"email": lecteur.email, "role": "PME_LECTEUR"},
    )
    assert invite.status_code == 201, invite.text
    headers = lecteur.headers(client)
    assert client.get(_url(company), headers=headers).status_code == 200
    assert client.get(_url(company), headers=headers).json()["items"][0]["code"] == "FIN"
    assert (
        client.post(
            _url(company),
            headers=headers,
            json={"kind": "project", "code": "BETA", "label": "Beta"},
        ).status_code
        == 403
    )


def test_module_inactif_refuse_les_dimensions(
    client: TestClient, make_company: MakeCompany
) -> None:
    company = make_company()
    assert client.get(_url(company), headers=company.headers).status_code == 403
    assert (
        client.post(
            _url(company),
            headers=company.headers,
            json={"kind": "project", "code": "X", "label": "X"},
        ).status_code
        == 403
    )


def test_creation_budget_par_compte_reste_sans_dimension(
    client: TestClient,
    db: Session,
    make_company: MakeCompany,
) -> None:
    """Les budgets existants (hors module BUDGETS) ne portent aucune dimension."""
    company = make_company()
    ledger = Ledger(client, company)
    years = client.get(f"{ledger.base}/fiscal-years", headers=company.headers)
    assert years.status_code == 200
    fiscal_year_id = years.json()[0]["id"]
    account = account_id(client, ledger.base, company.headers, "601")
    created = client.post(
        f"{ledger.base}/budgets",
        headers=company.headers,
        json={"fiscal_year_id": fiscal_year_id, "account_id": account, "amount": "1000"},
    )
    assert created.status_code == 201, created.text
    bind_tenant(db, company.id)
    budget = db.get_one(ExpenseBudget, created.json()["id"])
    assert budget.amount == 1000
    assert not hasattr(ExpenseBudget, "dimension_id")
    assert (
        db.scalars(select(BudgetDimension).where(BudgetDimension.tenant_id == company.id)).all()
        == []
    )
