"""C12-A : régressions de sécurité des fonctionnalités de décembre.

Complète les tests de chaque lot (L15b, V07d/V07e, V08c) sur les angles non
couverts : rôle lecteur sur les écritures budgétaires et analytiques, exercice
d'un autre dossier, injection d'en-têtes dans la notification commerciale.
"""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from kora.core.config import get_settings
from kora.db.tenant import bind_tenant
from kora.models.budgets import ExpenseBudget, ExpenseBudgetPhasing, ExpenseBudgetRevision
from kora.models.identity import User
from kora.tenancy.module_admin import bind_module_client
from kora.tenancy.module_config import set_module_override
from kora.tenancy.modules import Module
from tests.conftest import CompanyFixture, UserFixture
from tests.ledger_helpers import Ledger, account_id

LINE_SEPARATOR = chr(0x2028)
MakeCompany = Callable[..., CompanyFixture]
MakeUser = Callable[..., UserFixture]


def _reader(client: TestClient, company: CompanyFixture, make_user: MakeUser) -> dict[str, str]:
    reader = make_user()
    added = client.post(
        f"/api/v1/companies/{company.id}/members",
        headers=company.headers,
        json={"email": reader.email, "role": "PME_LECTEUR"},
    )
    assert added.status_code == 201, added.text
    return reader.headers(client)


def _year(client: TestClient, company: CompanyFixture) -> str:
    years = client.get(f"/api/v1/companies/{company.id}/fiscal-years", headers=company.headers)
    return str(years.json()[0]["id"])


def _budget(client: TestClient, company: CompanyFixture) -> str:
    base = f"/api/v1/companies/{company.id}"
    created = client.post(
        f"{base}/budgets",
        headers=company.headers,
        json={
            "fiscal_year_id": _year(client, company),
            "account_id": account_id(client, base, company.headers, "601"),
            "amount": "1200",
        },
    )
    assert created.status_code == 201, created.text
    return str(created.json()["id"])


def _counts(db: Session, company: CompanyFixture) -> tuple[int, int, int]:
    bind_tenant(db, company.id)
    return tuple(  # type: ignore[return-value]
        int(db.scalar(select(func.count()).select_from(model)) or 0)
        for model in (ExpenseBudget, ExpenseBudgetRevision, ExpenseBudgetPhasing)
    )


def test_lecteur_ne_cree_ni_ne_revise_ni_ne_repartit_un_budget(
    client: TestClient, db: Session, make_company: MakeCompany, make_user: MakeUser
) -> None:
    company = make_company()
    budget = _budget(client, company)
    reader = _reader(client, company, make_user)
    base = f"/api/v1/companies/{company.id}"
    before = _counts(db, company)
    months = len(
        client.get(
            f"{base}/budget-actuals/monthly",
            headers=reader,
            params={"fiscal_year_id": _year(client, company)},
        ).json()["months"]
    )
    for path, body in (
        (
            f"{base}/budgets",
            {
                "fiscal_year_id": _year(client, company),
                "account_id": account_id(client, base, company.headers, "605"),
                "amount": "10",
            },
        ),
        (
            f"{base}/budgets/{budget}/revisions",
            {"amount": "1", "reason": "Lecture seule", "expected_revision": 0},
        ),
        (f"{base}/budgets/{budget}/phasings", {"weights": [1] * months, "expected_version": 0}),
    ):
        response = client.post(path, headers=reader, json=body)
        assert response.status_code == 403, (path, response.text)
    # Le lecteur lit le suivi, sans aucun effet de ses tentatives d'écriture.
    assert (
        client.get(
            f"{base}/budget-actuals",
            headers=reader,
            params={"fiscal_year_id": _year(client, company)},
        ).status_code
        == 200
    )
    assert _counts(db, company) == before


def test_exercice_d_un_autre_dossier_refuse_sans_erreur_serveur(
    client: TestClient, make_company: MakeCompany
) -> None:
    mine, other = make_company(), make_company()
    foreign_year = _year(client, other)
    base = f"/api/v1/companies/{mine.id}"
    for path in ("budget-actuals", "budget-actuals/monthly"):
        response = client.get(
            f"{base}/{path}", headers=mine.headers, params={"fiscal_year_id": foreign_year}
        )
        assert response.status_code == 404, (path, response.text)
    created = client.post(
        f"{base}/budgets",
        headers=mine.headers,
        json={
            "fiscal_year_id": foreign_year,
            "account_id": account_id(client, base, mine.headers, "601"),
            "amount": "10",
        },
    )
    assert created.status_code == 404, created.text


def test_lecteur_ne_modifie_pas_l_analytique(
    client: TestClient, db: Session, make_company: MakeCompany, make_user: MakeUser
) -> None:
    company = make_company()
    admin = make_user()
    db.get_one(User, admin.id).is_platform_admin = True
    db.commit()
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
    db.commit()
    Ledger(client, company).posted([("605", 100, 0), ("571", 0, 100)], journal="CA")
    base = f"/api/v1/companies/{company.id}/analytics"
    center = client.post(
        f"{base}/centers", headers=company.headers, json={"code": "A", "label": "Atelier"}
    ).json()["id"]
    reader = _reader(client, company, make_user)
    line = client.get(
        f"{base}/lines", headers=reader, params={"fiscal_year_id": _year(client, company)}
    ).json()["items"][0]["line_id"]
    assert (
        client.post(
            f"{base}/centers", headers=reader, json={"code": "B", "label": "Boutique"}
        ).status_code
        == 403
    )
    allocation = client.post(
        f"{base}/lines/{line}/allocation",
        headers=reader,
        json={"weights": [{"center_id": center, "weight": 1}]},
    )
    assert allocation.status_code == 403
    assert client.get(f"{base}/lines/{line}/allocation", headers=reader).json()["shares"] == []


@pytest.mark.parametrize("separator", ["\r\n", "\n", "\r", LINE_SEPARATOR])
def test_notification_commerciale_sans_injection_d_en_tete(
    client: TestClient, mailbox: Any, monkeypatch: pytest.MonkeyPatch, separator: str
) -> None:
    monkeypatch.setattr(get_settings(), "sales_email", "ventes@dsig.test")
    company = f"Négoce SARL{separator}Bcc: victime@exemple.gn"
    body = {
        "full_name": "Test Sécurité",
        "company": company,
        "email": f"securite-{uuid.uuid4().hex[:8]}@exemple.gn",
        "sector": "commerce",
        "company_size": "1-9",
        "locale": "fr",
        "consent": True,
    }
    assert client.post("/api/v1/demo-requests", json=body).status_code == 202
    internal = mailbox.last_to("ventes@dsig.test")
    assert not any(char in internal.subject for char in ("\r", "\n", LINE_SEPARATOR))
    assert internal.subject.endswith("Négoce SARL Bcc: victime@exemple.gn")
