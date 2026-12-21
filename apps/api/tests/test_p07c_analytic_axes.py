"""P07-C : catalogue d'axes analytiques (identité), HTTP, isolation et RBAC."""

from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.db.tenant import bind_tenant
from kora.models.analytics import AnalyticAxis
from kora.models.audit import AuditEvent
from kora.models.identity import User
from kora.tenancy.module_admin import bind_module_client
from kora.tenancy.module_config import set_module_override
from kora.tenancy.modules import Module
from tests.conftest import CompanyFixture, UserFixture

MakeCompany = Callable[..., CompanyFixture]
MakeUser = Callable[..., UserFixture]


@pytest.fixture
def enable_analytics(db: Session, make_user: MakeUser) -> Callable[[CompanyFixture], None]:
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
        db.commit()

    return _enable


def _url(company: CompanyFixture, suffix: str = "") -> str:
    return f"/api/v1/companies/{company.id}/analytics{suffix}"


def test_creation_normalise_le_code_et_audite(
    client: TestClient,
    db: Session,
    make_company: MakeCompany,
    enable_analytics: Callable[[CompanyFixture], None],
) -> None:
    company = make_company()
    enable_analytics(company)
    created = client.post(
        _url(company, "/axes"),
        headers=company.headers,
        json={"code": " site ", "label": "Sites"},
    )
    assert created.status_code == 201, created.text
    axis_id = created.json()["id"]
    listed = client.get(_url(company, "/axes"), headers=company.headers)
    assert listed.status_code == 200
    items = listed.json()["items"]
    assert len(items) == 1
    assert items[0] == {
        "id": axis_id,
        "code": "SITE",
        "label": "Sites",
        "is_active": True,
    }
    assert (
        client.post(
            _url(company, "/axes"),
            headers=company.headers,
            json={"code": "SITE", "label": "Autre"},
        ).status_code
        == 409
    )
    assert (
        client.post(
            _url(company, "/axes"),
            headers=company.headers,
            json={"code": " ", "label": "Vide"},
        ).status_code
        == 422
    )
    bind_tenant(db, company.id)
    assert db.get_one(AnalyticAxis, axis_id).code == "SITE"
    assert db.scalars(
        select(AuditEvent).where(
            AuditEvent.tenant_id == company.id,
            AuditEvent.action == "analytic_axis.created",
            AuditEvent.entity_id == axis_id,
        )
    ).one().payload == {"code": "SITE", "label": "Sites"}


def test_isolation_entre_dossiers(
    client: TestClient,
    make_company: MakeCompany,
    enable_analytics: Callable[[CompanyFixture], None],
) -> None:
    mine, other = make_company(), make_company()
    enable_analytics(mine)
    enable_analytics(other)
    assert (
        client.post(
            _url(mine, "/axes"),
            headers=mine.headers,
            json={"code": "PROJET", "label": "Projets"},
        ).status_code
        == 201
    )
    assert client.get(_url(mine, "/axes"), headers=other.headers).status_code == 404
    assert (
        client.post(
            _url(mine, "/axes"),
            headers=other.headers,
            json={"code": "INTRUS", "label": "Intrus"},
        ).status_code
        == 404
    )
    assert client.get(_url(mine, "/axes"), headers=mine.headers).json()["items"][0]["code"] == (
        "PROJET"
    )


def test_lecteur_lit_mais_ne_cree_pas(
    client: TestClient,
    make_company: MakeCompany,
    make_user: MakeUser,
    enable_analytics: Callable[[CompanyFixture], None],
) -> None:
    company = make_company()
    enable_analytics(company)
    assert (
        client.post(
            _url(company, "/axes"),
            headers=company.headers,
            json={"code": "SITE", "label": "Sites"},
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
    assert client.get(_url(company, "/axes"), headers=headers).status_code == 200
    assert client.get(_url(company, "/axes"), headers=headers).json()["items"][0]["code"] == "SITE"
    assert (
        client.post(
            _url(company, "/axes"),
            headers=headers,
            json={"code": "PROJET", "label": "Projets"},
        ).status_code
        == 403
    )


def test_module_inactif_refuse_les_axes(client: TestClient, make_company: MakeCompany) -> None:
    company = make_company()
    assert client.get(_url(company, "/axes"), headers=company.headers).status_code == 403
    assert (
        client.post(
            _url(company, "/axes"),
            headers=company.headers,
            json={"code": "SITE", "label": "Sites"},
        ).status_code
        == 403
    )
