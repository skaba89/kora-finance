"""P18 : preview et enregistrement de proposition de cession (jamais postée)."""

import uuid
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.db.tenant import bind_tenant
from kora.models.audit import AuditEvent
from kora.models.identity import User
from kora.models.ledger import JournalEntry
from kora.tenancy.module_admin import bind_module_client
from kora.tenancy.module_config import set_module_override
from kora.tenancy.modules import Module
from tests.conftest import CompanyFixture, UserFixture

MakeCompany = Callable[..., CompanyFixture]
MakeUser = Callable[..., UserFixture]

ASSET = {
    "code": "IMM-CESS-001",
    "label": "Camionnette utilitaire",
    "acquired_on": "2024-01-10",
    "cost": "11000000",
    "residual": "1000000",
    "periods": 3,
}

DISPOSAL = {
    "disposed_on": "2026-06-15",
    "proceeds": "5000000",
    "completed_periods": 2,
    "kind": "current",
}


@pytest.fixture
def enable_assets(db: Session, make_user: MakeUser) -> Callable[[CompanyFixture], None]:
    admin = make_user()
    user = db.get_one(User, admin.id)
    user.is_platform_admin = True
    db.commit()

    def _enable(company: CompanyFixture) -> None:
        bind_module_client(db, admin.id, company.id)
        set_module_override(
            db,
            company.id,
            actor_id=admin.id,
            module=Module.ASSETS,
            enabled=True,
            expected_revision=0,
        )
        db.commit()

    return _enable


def _url(company: CompanyFixture, suffix: str = "") -> str:
    return f"/api/v1/companies/{company.id}/fixed-assets{suffix}"


def _create_asset(
    client: TestClient,
    company: CompanyFixture,
    enable_assets: Callable[[CompanyFixture], None],
) -> str:
    enable_assets(company)
    created = client.post(_url(company), headers=company.headers, json=ASSET)
    assert created.status_code == 201, created.text
    asset_id = created.json()["id"]
    assert isinstance(asset_id, str)
    return asset_id


def test_preview_cession_sans_persistance_ni_ecriture(
    client: TestClient,
    db: Session,
    make_company: MakeCompany,
    enable_assets: Callable[[CompanyFixture], None],
) -> None:
    company = make_company()
    asset_id = _create_asset(client, company, enable_assets)
    response = client.post(
        _url(company, f"/{asset_id}/disposal-preview"),
        headers=company.headers,
        json=DISPOSAL,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["posting_disabled"] is True
    assert body["recorded"] is False
    # Base amortissable 10 000 000 sur 3 périodes : 2/3 arrondis à l'unité la plus proche.
    assert body["accumulated_depreciation"] == "6666667"
    assert body["carrying_amount"] == "4333333"
    assert body["result_amount"] == "666667"  # 5 000 000 - 4 333 333
    assert body["proceeds"] == "5000000"
    assert sum(int(line["debit"]) for line in body["lines"]) == sum(
        int(line["credit"]) for line in body["lines"]
    )
    assert any("expert-comptable guinéen" in w for w in body["warnings"])

    bind_tenant(db, company.id)
    assert (
        db.scalars(
            select(AuditEvent).where(
                AuditEvent.tenant_id == company.id,
                AuditEvent.action == "asset.disposal_proposed",
            )
        ).all()
        == []
    )
    assert db.scalars(select(JournalEntry).where(JournalEntry.tenant_id == company.id)).all() == []


def test_enregistrement_proposition_audit_sans_ecriture(
    client: TestClient,
    db: Session,
    make_company: MakeCompany,
    enable_assets: Callable[[CompanyFixture], None],
) -> None:
    company = make_company()
    asset_id = _create_asset(client, company, enable_assets)
    response = client.post(
        _url(company, f"/{asset_id}/disposal-proposals"),
        headers=company.headers,
        json={**DISPOSAL, "note": "Cession au garage voisin"},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["recorded"] is True
    assert body["posting_disabled"] is True

    bind_tenant(db, company.id)
    event = db.scalars(
        select(AuditEvent).where(
            AuditEvent.tenant_id == company.id,
            AuditEvent.action == "asset.disposal_proposed",
        )
    ).one()
    assert event.entity_id == asset_id
    assert event.payload["proceeds"] == 5_000_000
    assert event.payload["carrying_amount"] == 4_333_333
    assert event.payload["posting_disabled"] is True
    assert event.payload["note"] == "Cession au garage voisin"
    assert db.scalars(select(JournalEntry).where(JournalEntry.tenant_id == company.id)).all() == []


def test_isolation_et_module_inactif(
    client: TestClient,
    make_company: MakeCompany,
    enable_assets: Callable[[CompanyFixture], None],
) -> None:
    mine, other = make_company(), make_company()
    asset_id = _create_asset(client, mine, enable_assets)
    assert (
        client.post(
            _url(mine, f"/{asset_id}/disposal-preview"),
            headers=other.headers,
            json=DISPOSAL,
        ).status_code
        == 404
    )
    assert (
        client.post(
            _url(other, f"/{asset_id}/disposal-proposals"),
            headers=other.headers,
            json=DISPOSAL,
        ).status_code
        == 403
    )
    missing = client.post(
        _url(mine, f"/{uuid.uuid4()}/disposal-preview"),
        headers=mine.headers,
        json=DISPOSAL,
    )
    assert missing.status_code == 404


def test_date_avant_acquisition_refusee(
    client: TestClient,
    make_company: MakeCompany,
    enable_assets: Callable[[CompanyFixture], None],
) -> None:
    company = make_company()
    asset_id = _create_asset(client, company, enable_assets)
    response = client.post(
        _url(company, f"/{asset_id}/disposal-preview"),
        headers=company.headers,
        json={**DISPOSAL, "disposed_on": "2023-01-01"},
    )
    assert response.status_code == 422, response.text
