"""V09c : registre des immobilisations exposé en HTTP derrière le module « assets ».

Module livré mais désactivé par défaut ; activation réelle par le service
d'administration plateforme audité (aucun contournement du garde)."""

import uuid
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.db.tenant import bind_tenant
from kora.models.assets import FixedAsset
from kora.models.audit import AuditEvent
from kora.models.identity import User
from kora.tenancy.module_admin import bind_module_client
from kora.tenancy.module_config import module_configuration, set_module_override
from kora.tenancy.modules import CATALOG, Module, ModuleStatus
from tests.conftest import CompanyFixture, UserFixture

MakeCompany = Callable[..., CompanyFixture]
MakeUser = Callable[..., UserFixture]
ASSET = {
    "code": "IMM-2026-001",
    "label": "Groupe électrogène 100 kVA",
    "acquired_on": "2026-01-15",
    "cost": "36000000",
    "residual": "1000001",
    "periods": 4,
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


def test_module_livre_mais_desactive_par_defaut(db: Session, make_company: MakeCompany) -> None:
    assert CATALOG[Module.ASSETS].released is True
    assert CATALOG[Module.ASSETS].default_enabled is False
    company = make_company()
    bind_tenant(db, company.id)
    states = {row.module: row.configured_status for row in module_configuration(db, company.id)}
    assert states[Module.ASSETS] == ModuleStatus.DISABLED


def test_module_inactif_refuse_lecture_et_creation(
    client: TestClient, db: Session, make_company: MakeCompany
) -> None:
    company = make_company()
    for response in (
        client.get(_url(company), headers=company.headers),
        client.get(_url(company, "/summary"), headers=company.headers),
        client.get(_url(company, f"/{uuid.uuid4()}/schedule"), headers=company.headers),
        client.post(_url(company), headers=company.headers, json=ASSET),
    ):
        assert response.status_code == 403, response.text
    bind_tenant(db, company.id)
    assert db.scalars(select(FixedAsset).where(FixedAsset.tenant_id == company.id)).all() == []


def test_cycle_creation_registre_synthese_echeancier(
    client: TestClient,
    db: Session,
    make_company: MakeCompany,
    enable_assets: Callable[[CompanyFixture], None],
) -> None:
    company = make_company()
    enable_assets(company)
    created = client.post(_url(company), headers=company.headers, json=ASSET)
    assert created.status_code == 201, created.text
    asset_id = created.json()["id"]

    page = client.get(_url(company), headers=company.headers).json()
    assert [item["code"] for item in page["items"]] == ["IMM-2026-001"]
    item = page["items"][0]
    assert item["cost"] == "36000000"
    assert item["residual"] == "1000001"
    assert item["currency"] == "GNF"

    summary = client.get(_url(company, "/summary"), headers=company.headers).json()
    assert summary == [
        {
            "currency": "GNF",
            "count": 1,
            "cost": "36000000",
            "residual": "1000001",
            "depreciable_base": "34999999",
        }
    ]

    schedule = client.get(_url(company, f"/{asset_id}/schedule"), headers=company.headers)
    assert schedule.status_code == 200, schedule.text
    periods = schedule.json()["periods"]
    # 34 999 999 / 4 : le reste (3) est réparti sur les premières périodes, sans perte.
    assert [p["expense"] for p in periods] == ["8750000", "8750000", "8750000", "8749999"]
    assert sum(int(p["expense"]) for p in periods) == 34_999_999
    assert periods[-1]["accumulated"] == "34999999"
    assert periods[-1]["carrying_amount"] == "1000001"

    bind_tenant(db, company.id)
    event = db.scalars(
        select(AuditEvent).where(
            AuditEvent.tenant_id == company.id, AuditEvent.action == "asset.created"
        )
    ).one()
    assert event.payload["code"] == "IMM-2026-001"


def test_reference_en_double_conflit_et_donnees_invalides(
    client: TestClient, make_company: MakeCompany, enable_assets: Callable[[CompanyFixture], None]
) -> None:
    company = make_company()
    enable_assets(company)
    assert client.post(_url(company), headers=company.headers, json=ASSET).status_code == 201
    duplicate = client.post(_url(company), headers=company.headers, json=ASSET)
    assert duplicate.status_code == 409, duplicate.text
    for invalid in (
        {**ASSET, "code": "IMM-X", "residual": "36000001"},  # résiduelle > coût
        {**ASSET, "code": "IMM-Y", "cost": "12.5"},  # montant non entier
        {**ASSET, "code": "IMM-Z", "periods": 0},
        {**ASSET, "code": "IMM-W", "inconnu": True},  # champ inconnu refusé
    ):
        response = client.post(_url(company), headers=company.headers, json=invalid)
        assert response.status_code == 422, (invalid, response.text)


def test_isolation_entre_dossiers_actives(
    client: TestClient, make_company: MakeCompany, enable_assets: Callable[[CompanyFixture], None]
) -> None:
    mine, other = make_company(), make_company()
    enable_assets(mine)
    asset_id = client.post(_url(mine), headers=mine.headers, json=ASSET).json()["id"]
    # L'autre dirigeant ne voit ni le dossier ni l'immobilisation.
    assert client.get(_url(mine), headers=other.headers).status_code == 404
    assert client.get(_url(mine, f"/{asset_id}/schedule"), headers=other.headers).status_code == 404
    # Identifiant étranger appelé depuis son propre dossier : 403 (module inactif chez lui).
    assert (
        client.get(_url(other, f"/{asset_id}/schedule"), headers=other.headers).status_code == 403
    )
    # Identifiant inconnu dans un dossier actif : 404.
    missing = client.get(_url(mine, f"/{uuid.uuid4()}/schedule"), headers=mine.headers)
    assert missing.status_code == 404


def test_pagination_bornee(
    client: TestClient, make_company: MakeCompany, enable_assets: Callable[[CompanyFixture], None]
) -> None:
    company = make_company()
    enable_assets(company)
    for index in range(3):
        body = {**ASSET, "code": f"IMM-{index}"}
        assert client.post(_url(company), headers=company.headers, json=body).status_code == 201
    page = client.get(_url(company), headers=company.headers, params={"limit": 2, "offset": 1})
    assert [i["code"] for i in page.json()["items"]] == ["IMM-1", "IMM-2"]
    assert (
        client.get(_url(company), headers=company.headers, params={"limit": 201}).status_code == 422
    )
