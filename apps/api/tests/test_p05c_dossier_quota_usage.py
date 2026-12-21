"""P05-C : projection dossiers actifs + lecture plateforme (sans refus métier)."""

import uuid
from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from kora.core.config import get_settings
from kora.db.tenant import bind_tenant
from kora.models.common import utcnow
from kora.models.identity import User
from kora.models.licenses import CommercialLicensePeriod
from kora.models.offers import CommercialOfferVersion
from kora.tenancy.commercial_scope import CommercialScope, ScopeKind
from kora.tenancy.dossier_quota import (
    company_commercial_scope,
    count_active_dossiers,
    read_commercial_quota_usage,
)
from kora.tenancy.quota_policy import QuotaPolicy
from kora.tenancy.quota_usage import summarize_scope_usage
from kora.tenancy.scope_guard import remaining_capacity
from tests.conftest import CompanyFixture, UserFixture

MakeUser = Callable[..., UserFixture]
MakeCompany = Callable[..., CompanyFixture]


def test_usage_dossiers_reutilise_remaining_capacity() -> None:
    scope = CommercialScope(kind=ScopeKind.COMPANY, subject_id=uuid.uuid4())
    result = summarize_scope_usage(
        scope,
        QuotaPolicy(active_dossiers=3, collaborators=5),
        active_dossiers=2,
        collaborators=5,
    )
    assert result.dossiers.remaining == remaining_capacity(2, 3)
    assert result.dossiers.permits_next
    assert result.collaborators.remaining == remaining_capacity(5, 5)
    assert not result.collaborators.permits_next


def test_plafond_exact_dossier_bloque_la_creation_pure() -> None:
    scope = CommercialScope(kind=ScopeKind.FIRM, subject_id=uuid.uuid4())
    result = summarize_scope_usage(
        scope, QuotaPolicy(active_dossiers=2), active_dossiers=2, collaborators=0
    )
    assert result.dossiers.remaining == 0
    assert not result.dossiers.permits_next
    assert not result.dossiers.exceeded


def test_perimetre_dossier_courant() -> None:
    company_id = uuid.uuid4()
    scope = company_commercial_scope(company_id)
    assert scope.kind is ScopeKind.COMPANY
    assert scope.subject_id == company_id


@pytest.fixture
def license_with(owner_engine: Engine) -> Callable[[CompanyFixture, int | None, int | None], None]:
    """Période de licence couvrant aujourd'hui, plafonds dossiers/collaborateurs."""

    def _license(
        company: CompanyFixture,
        active_dossiers: int | None,
        collaborators: int | None = None,
    ) -> None:
        code = f"p05c-{uuid.uuid4().hex}"
        today = utcnow().date()
        with Session(owner_engine) as owner:
            bind_tenant(owner, company.id)
            owner.add(
                CommercialOfferVersion(
                    code=code,
                    version=1,
                    modules=["sales"],
                    active_dossiers=active_dossiers,
                    collaborators=collaborators,
                )
            )
            owner.flush()
            owner.add(
                CommercialLicensePeriod(
                    tenant_id=company.id,
                    offer_code=code,
                    offer_version=1,
                    kind="paid",
                    starts_on=today - timedelta(days=1),
                    ends_on=today + timedelta(days=30),
                    suspended=False,
                )
            )
            owner.commit()

    return _license


@pytest.fixture
def mode(monkeypatch: pytest.MonkeyPatch) -> Callable[[str], None]:
    def _set(value: str) -> None:
        monkeypatch.setattr(get_settings(), "commercial_quota_mode", value)

    return _set


def test_comptage_dossier_company_et_firm(
    client: TestClient,
    db: Session,
    make_company: MakeCompany,
    make_user: MakeUser,
) -> None:
    owner = make_user(verified=True)
    company = make_company(owner=owner)
    alone = CommercialScope(kind=ScopeKind.COMPANY, subject_id=company.id)
    assert count_active_dossiers(db, alone) == 1
    missing = CommercialScope(kind=ScopeKind.COMPANY, subject_id=uuid.uuid4())
    assert count_active_dossiers(db, missing) == 0

    empty_firm = CommercialScope(kind=ScopeKind.FIRM, subject_id=uuid.uuid4())
    assert count_active_dossiers(db, empty_firm) == 0

    # Cabinet avec deux dossiers clients : le périmètre FIRM les compte tous.
    admin = make_user(verified=True)
    firm = client.post(
        "/api/v1/firms", headers=admin.headers(client), json={"name": "Cabinet P05-C"}
    ).json()
    first = make_company(owner=admin, firm_id=firm["id"])
    second = make_company(owner=admin, firm_id=firm["id"])
    firm_scope = CommercialScope(kind=ScopeKind.FIRM, subject_id=uuid.UUID(firm["id"]))
    assert count_active_dossiers(db, firm_scope) == 2
    assert first.id != second.id


def test_lecture_plateforme_usage_combine(
    client: TestClient,
    *,
    db: Session,
    make_company: MakeCompany,
    make_user: MakeUser,
    license_with: Callable[[CompanyFixture, int | None, int | None], None],
    mode: Callable[[str], None],
) -> None:
    mode("observe")
    company = make_company(owner=make_user(verified=True))
    license_with(company, 3, 2)

    admin = make_user()
    db.get_one(User, admin.id).is_platform_admin = True
    db.commit()
    headers = admin.headers(client)

    response = client.get(
        f"/api/v1/platform/module-clients/{company.id}/quota-usage", headers=headers
    )
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    assert body["scope_kind"] == "company"
    assert body["licensed"] is True
    assert body["mode"] == "observe"
    assert body["dossiers"] == {
        "used": 1,
        "limit": 3,
        "remaining": 2,
        "exceeded": False,
        "permits_next": True,
    }
    assert body["collaborators"] == {
        "used": 1,  # dirigeant
        "limit": 2,
        "remaining": 1,
        "exceeded": False,
        "permits_next": True,
    }

    # Route legacy collaborateurs toujours disponible.
    legacy = client.get(
        f"/api/v1/platform/module-clients/{company.id}/collaborator-usage", headers=headers
    )
    assert legacy.status_code == 200
    assert legacy.json() == {"used": 1, "limit": 2, "licensed": True, "mode": "observe"}

    forbidden = client.get(
        f"/api/v1/platform/module-clients/{company.id}/quota-usage", headers=company.headers
    )
    assert forbidden.status_code == 403


def test_sans_licence_et_plafond_nul_en_observation(
    client: TestClient,
    *,
    db: Session,
    make_company: MakeCompany,
    make_user: MakeUser,
    license_with: Callable[[CompanyFixture, int | None, int | None], None],
    mode: Callable[[str], None],
) -> None:
    mode("observe")
    admin = make_user()
    db.get_one(User, admin.id).is_platform_admin = True
    db.commit()
    headers = admin.headers(client)

    unlicensed = make_company(owner=make_user(verified=True))
    bare = client.get(
        f"/api/v1/platform/module-clients/{unlicensed.id}/quota-usage", headers=headers
    ).json()
    assert bare["licensed"] is False
    assert bare["dossiers"]["used"] == 1
    assert bare["dossiers"]["limit"] is None
    assert bare["dossiers"]["remaining"] is None
    assert bare["dossiers"]["permits_next"] is True

    capped = make_company(owner=make_user(verified=True))
    license_with(capped, 0, 0)
    # Observation : la lecture signale l'impossibilité de créer, sans refus HTTP ici.
    bind_tenant(db, None)
    snapshot = read_commercial_quota_usage(db, actor_id=admin.id, company_id=capped.id)
    assert snapshot.usage.dossiers.used == 1
    assert snapshot.usage.dossiers.limit == 0
    assert snapshot.usage.dossiers.remaining == 0
    assert not snapshot.usage.dossiers.permits_next
    assert snapshot.usage.dossiers.exceeded
    assert snapshot.mode == "observe"

    http = client.get(f"/api/v1/platform/module-clients/{capped.id}/quota-usage", headers=headers)
    assert http.status_code == 200, http.text
    assert http.json()["dossiers"]["permits_next"] is False
    assert http.json()["dossiers"]["exceeded"] is True
