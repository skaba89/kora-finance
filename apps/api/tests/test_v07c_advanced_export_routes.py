"""V07c : routes HTTP des exports avancés (budget, analytique, amortissements).

Fichiers PDF/XLSX non mis en cache, audit, isolation des dossiers, refus avant
quota d'une ressource absente ou étrangère, modules non livrés verrouillés."""

import uuid
from collections.abc import Callable, Iterator
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.accounting.asset_creation import AssetInput, create_asset
from kora.api.v1 import exports as exports_routes
from kora.core.config import get_settings
from kora.db.tenant import bind_tenant
from kora.models.audit import AuditEvent
from kora.models.identity import User
from tests.conftest import CompanyFixture

MakeCompany = Callable[..., CompanyFixture]
SIGNATURES = {"pdf": b"%PDF-", "xlsx": b"PK"}


@pytest.fixture
def limit_exports(monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[[int, int], None]]:
    def _fixe(utilisateur: int, dossier: int) -> None:
        monkeypatch.setenv("KORA_EXPORTS_PER_USER_PER_HOUR", str(utilisateur))
        monkeypatch.setenv("KORA_EXPORTS_PER_COMPANY_PER_HOUR", str(dossier))
        get_settings.cache_clear()

    yield _fixe
    get_settings.cache_clear()


@pytest.fixture
def modules_actifs(monkeypatch: pytest.MonkeyPatch) -> None:
    """Simule l'activation des modules Analytique et Immobilisations (non livrés)."""
    monkeypatch.setattr(exports_routes, "require_enabled_module", lambda *_args: None)


def _exercice(client: TestClient, company: CompanyFixture) -> str:
    years = client.get(
        f"/api/v1/companies/{company.id}/fiscal-years", headers=company.headers
    ).json()
    return str(years[0]["id"])


def _immobilisation(db: Session, company: CompanyFixture) -> uuid.UUID:
    user = db.get_one(User, company.owner.id)
    asset_id = create_asset(
        db,
        user,
        company.id,
        AssetInput("IMM-V07C", "Groupe électrogène", date(2026, 1, 1), 36_000_000, 0, 3),
    )
    db.commit()
    return asset_id


def _audits(db: Session, company: CompanyFixture) -> list[AuditEvent]:
    bind_tenant(db, company.id)
    return list(
        db.scalars(
            select(AuditEvent).where(
                AuditEvent.tenant_id == company.id, AuditEvent.action == "export.generated"
            )
        )
    )


@pytest.mark.parametrize("file_format", ["pdf", "xlsx"])
def test_export_budget_telecharge_et_trace(
    client: TestClient, db: Session, make_company: MakeCompany, file_format: str
) -> None:
    company = make_company()
    response = client.get(
        f"/api/v1/companies/{company.id}/exports/budget",
        headers=company.headers,
        params={"fiscal_year_id": _exercice(client, company), "format": file_format},
    )
    assert response.status_code == 200, response.text
    assert response.content.startswith(SIGNATURES[file_format])
    assert response.headers["Cache-Control"] == "no-store"
    assert f".{file_format}" in response.headers["Content-Disposition"]
    assert response.headers["Content-Disposition"].startswith("attachment;")
    events = _audits(db, company)
    assert [(e.payload["type"], e.payload["format"]) for e in events] == [("budget", file_format)]


@pytest.mark.parametrize("file_format", ["pdf", "xlsx"])
def test_export_analytique_avec_module_actif(
    client: TestClient,
    db: Session,
    make_company: MakeCompany,
    modules_actifs: None,
    file_format: str,
) -> None:
    company = make_company()
    response = client.get(
        f"/api/v1/companies/{company.id}/exports/analytic",
        headers=company.headers,
        params={"fiscal_year_id": _exercice(client, company), "format": file_format},
    )
    assert response.status_code == 200, response.text
    assert response.content.startswith(SIGNATURES[file_format])
    assert response.headers["Cache-Control"] == "no-store"
    assert [e.payload["type"] for e in _audits(db, company)] == ["analytique"]


@pytest.mark.parametrize("file_format", ["pdf", "xlsx"])
def test_export_echeancier_avec_module_actif(
    client: TestClient,
    db: Session,
    make_company: MakeCompany,
    modules_actifs: None,
    file_format: str,
) -> None:
    company = make_company()
    asset_id = _immobilisation(db, company)
    response = client.get(
        f"/api/v1/companies/{company.id}/exports/fixed-assets/{asset_id}/depreciation-schedule",
        headers=company.headers,
        params={"format": file_format},
    )
    assert response.status_code == 200, response.text
    assert response.content.startswith(SIGNATURES[file_format])
    assert [e.payload["type"] for e in _audits(db, company)] == ["amortissements"]


def test_modules_non_livres_refuses_sans_consommer_le_quota(
    client: TestClient,
    db: Session,
    make_company: MakeCompany,
    limit_exports: Callable[[int, int], None],
) -> None:
    company = make_company()
    asset_id = _immobilisation(db, company)
    limit_exports(1, 1)
    base = f"/api/v1/companies/{company.id}/exports"
    analytic = client.get(
        f"{base}/analytic",
        headers=company.headers,
        params={"fiscal_year_id": _exercice(client, company), "format": "pdf"},
    )
    schedule = client.get(
        f"{base}/fixed-assets/{asset_id}/depreciation-schedule",
        headers=company.headers,
        params={"format": "pdf"},
    )
    assert analytic.status_code == 403, analytic.text
    assert schedule.status_code == 403, schedule.text
    assert _audits(db, company) == []
    # Le quota (1 export) n'a pas été consommé par les refus.
    budget = client.get(
        f"{base}/budget",
        headers=company.headers,
        params={"fiscal_year_id": _exercice(client, company), "format": "xlsx"},
    )
    assert budget.status_code == 200, budget.text


def test_ressource_absente_ou_etrangere_refusee_avant_le_quota(
    client: TestClient,
    db: Session,
    make_company: MakeCompany,
    modules_actifs: None,
    limit_exports: Callable[[int, int], None],
) -> None:
    mine, other = make_company(), make_company()
    foreign_year = _exercice(client, other)
    foreign_asset = _immobilisation(db, other)
    limit_exports(1, 1)
    base = f"/api/v1/companies/{mine.id}/exports"
    for path, params in (
        ("budget", {"fiscal_year_id": foreign_year, "format": "pdf"}),
        ("budget", {"fiscal_year_id": str(uuid.uuid4()), "format": "pdf"}),
        ("analytic", {"fiscal_year_id": foreign_year, "format": "xlsx"}),
        (f"fixed-assets/{foreign_asset}/depreciation-schedule", {"format": "pdf"}),
        (f"fixed-assets/{uuid.uuid4()}/depreciation-schedule", {"format": "xlsx"}),
    ):
        response = client.get(f"{base}/{path}", headers=mine.headers, params=params)
        assert response.status_code == 404, (path, response.text)
    assert _audits(db, mine) == []
    # Les refus n'ont pas entamé le quota : l'export légitime passe encore.
    ok = client.get(
        f"{base}/budget",
        headers=mine.headers,
        params={"fiscal_year_id": _exercice(client, mine), "format": "pdf"},
    )
    assert ok.status_code == 200, ok.text


def test_dossier_dun_autre_utilisateur_introuvable(
    client: TestClient, db: Session, make_company: MakeCompany, modules_actifs: None
) -> None:
    mine, other = make_company(), make_company()
    asset_id = _immobilisation(db, mine)
    base = f"/api/v1/companies/{mine.id}/exports"
    for path, params in (
        ("budget", {"fiscal_year_id": _exercice(client, mine), "format": "pdf"}),
        ("analytic", {"fiscal_year_id": _exercice(client, mine), "format": "pdf"}),
        (f"fixed-assets/{asset_id}/depreciation-schedule", {"format": "pdf"}),
    ):
        response = client.get(f"{base}/{path}", headers=other.headers, params=params)
        assert response.status_code == 404, (path, response.text)
    assert _audits(db, mine) == []


def test_format_invalide_refuse(client: TestClient, make_company: MakeCompany) -> None:
    company = make_company()
    response = client.get(
        f"/api/v1/companies/{company.id}/exports/budget",
        headers=company.headers,
        params={"fiscal_year_id": _exercice(client, company), "format": "csv"},
    )
    assert response.status_code == 422


def test_quota_partage_avec_les_exports_existants(
    client: TestClient, make_company: MakeCompany, limit_exports: Callable[[int, int], None]
) -> None:
    company = make_company()
    limit_exports(1, 100)
    year = _exercice(client, company)
    first = client.get(
        f"/api/v1/companies/{company.id}/exports/trial-balance",
        headers=company.headers,
        params={"fiscal_year_id": year, "format": "xlsx"},
    )
    assert first.status_code == 200, first.text
    blocked = client.get(
        f"/api/v1/companies/{company.id}/exports/budget",
        headers=company.headers,
        params={"fiscal_year_id": year, "format": "xlsx"},
    )
    assert blocked.status_code == 429, blocked.text
    assert blocked.headers["Retry-After"].isdigit()
