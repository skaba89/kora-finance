"""V08c : comptabilité analytique exposée en HTTP derrière le module « analytics ».

Module livré mais désactivé par défaut ; activation réelle par le service
d'administration plateforme audité. Le grand livre n'est jamais modifié."""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.db.tenant import bind_tenant
from kora.models.audit import AuditEvent
from kora.models.identity import User
from kora.models.ledger import JournalLine
from kora.tenancy.module_admin import bind_module_client
from kora.tenancy.module_config import module_configuration, set_module_override
from kora.tenancy.modules import CATALOG, Module, ModuleStatus
from tests.conftest import CompanyFixture, UserFixture
from tests.ledger_helpers import Ledger

MakeCompany = Callable[..., CompanyFixture]
MakeUser = Callable[..., UserFixture]


@pytest.fixture
def enable_analytics(db: Session, make_user: MakeUser) -> Callable[[CompanyFixture], None]:
    admin = make_user()
    db.get_one(User, admin.id).is_platform_admin = True
    db.commit()

    def _enable(company: CompanyFixture) -> None:
        bind_tenant(db, None)  # contexte plateforme, même après un premier dossier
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


def _year(client: TestClient, company: CompanyFixture) -> str:
    years = client.get(f"/api/v1/companies/{company.id}/fiscal-years", headers=company.headers)
    return str(years.json()[0]["id"])


def _lines(client: TestClient, company: CompanyFixture, **params: Any) -> dict[str, Any]:
    response = client.get(
        _url(company, "/lines"),
        headers=company.headers,
        params={"fiscal_year_id": _year(client, company), **params},
    )
    assert response.status_code == 200, response.text
    return dict(response.json())


def _center(client: TestClient, company: CompanyFixture, code: str, label: str) -> str:
    response = client.post(
        _url(company, "/centers"), headers=company.headers, json={"code": code, "label": label}
    )
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def test_module_livre_mais_desactive_par_defaut(db: Session, make_company: MakeCompany) -> None:
    assert CATALOG[Module.ANALYTICS].released is True
    assert CATALOG[Module.ANALYTICS].default_enabled is False
    company = make_company()
    bind_tenant(db, company.id)
    states = {row.module: row.configured_status for row in module_configuration(db, company.id)}
    assert states[Module.ANALYTICS] == ModuleStatus.DISABLED


def test_module_inactif_refuse_toutes_les_routes(
    client: TestClient, make_company: MakeCompany
) -> None:
    company = make_company()
    year = _year(client, company)
    line = uuid.uuid4()
    for response in (
        client.get(_url(company, "/centers"), headers=company.headers),
        client.post(
            _url(company, "/centers"), headers=company.headers, json={"code": "A", "label": "B"}
        ),
        client.get(
            _url(company, "/totals"), headers=company.headers, params={"fiscal_year_id": year}
        ),
        client.get(
            _url(company, "/lines"), headers=company.headers, params={"fiscal_year_id": year}
        ),
        client.get(_url(company, f"/lines/{line}/allocation"), headers=company.headers),
        client.post(
            _url(company, f"/lines/{line}/allocation"),
            headers=company.headers,
            json={"weights": [{"center_id": str(uuid.uuid4()), "weight": 1}]},
        ),
    ):
        assert response.status_code == 403, response.text


def test_cycle_centres_lignes_ventilation_totaux(
    client: TestClient,
    db: Session,
    make_company: MakeCompany,
    enable_analytics: Callable[[CompanyFixture], None],
) -> None:
    company = make_company()
    enable_analytics(company)
    ledger = Ledger(client, company)
    # Une charge (classe 6) et un produit (classe 7) ; la trésorerie n'est pas ventilable.
    ledger.posted([("605", 1001, 0), ("571", 0, 1001)], journal="CA")
    ledger.posted([("571", 500, 0), ("701", 0, 500)], journal="VT")
    ledger.create([("605", 70, 0), ("571", 0, 70)], journal="CA")  # brouillon ignoré

    atelier = _center(client, company, "ATL", "Atelier")
    boutique = _center(client, company, "BTQ", "Boutique")
    centers = client.get(_url(company, "/centers"), headers=company.headers).json()["items"]
    assert [c["code"] for c in centers] == ["ATL", "BTQ"]
    assert (
        client.post(
            _url(company, "/centers"), headers=company.headers, json={"code": "ATL", "label": "X"}
        ).status_code
        == 409
    )

    page = _lines(client, company)
    assert page["total"] == 2
    by_account = {item["account_number"][:3]: item for item in page["items"]}
    assert set(by_account) == {"605", "701"}
    assert by_account["605"]["amount"] == "1001"
    assert by_account["701"]["amount"] == "-500"
    assert all(item["allocated"] is False for item in page["items"])

    charge = by_account["605"]["line_id"]
    allocated = client.post(
        _url(company, f"/lines/{charge}/allocation"),
        headers=company.headers,
        json={
            "weights": [{"center_id": atelier, "weight": 2}, {"center_id": boutique, "weight": 1}]
        },
    )
    assert allocated.status_code == 201, allocated.text
    shares = {s["center_id"]: s["amount"] for s in allocated.json()["shares"]}
    # 1001 × 2/3 = 667,33 et 1001 × 1/3 = 333,67 : plus forts restes, total conservé.
    assert shares == {atelier: "667", boutique: "334"}

    again = client.post(
        _url(company, f"/lines/{charge}/allocation"),
        headers=company.headers,
        json={"weights": [{"center_id": atelier, "weight": 1}]},
    )
    assert again.status_code == 409

    read = client.get(_url(company, f"/lines/{charge}/allocation"), headers=company.headers)
    assert {s["center_id"]: s["amount"] for s in read.json()["shares"]} == shares

    pending = _lines(client, company, pending_only=True)
    assert [item["account_number"][:3] for item in pending["items"]] == ["701"]

    totals = client.get(
        _url(company, "/totals"),
        headers=company.headers,
        params={"fiscal_year_id": _year(client, company)},
    ).json()
    assert [(t["code"], t["amount"]) for t in totals] == [("ATL", "667"), ("BTQ", "334")]

    # Le grand livre n'a pas bougé et la ventilation est auditée.
    bind_tenant(db, company.id)
    line = db.get_one(JournalLine, uuid.UUID(charge))
    assert (line.debit, line.credit) == (1001, 0)
    assert db.scalars(
        select(AuditEvent).where(
            AuditEvent.tenant_id == company.id,
            AuditEvent.action == "analytic_allocation.created",
            AuditEvent.entity_id == charge,
        )
    ).one()


def test_ventilation_invalide_refusee(
    client: TestClient,
    make_company: MakeCompany,
    enable_analytics: Callable[[CompanyFixture], None],
) -> None:
    company = make_company()
    enable_analytics(company)
    Ledger(client, company).posted([("605", 100, 0), ("571", 0, 100)], journal="CA")
    center = _center(client, company, "A", "Administration")
    line = _lines(client, company)["items"][0]["line_id"]
    url = _url(company, f"/lines/{line}/allocation")
    cases = [
        ({"weights": []}, 422),
        ({"weights": [{"center_id": center, "weight": 0}]}, 422),
        (
            {"weights": [{"center_id": center, "weight": 1}, {"center_id": center, "weight": 1}]},
            422,
        ),
        ({"weights": [{"center_id": str(uuid.uuid4()), "weight": 1}]}, 404),
        ({"weights": [{"center_id": center, "weight": 1}], "extra": 1}, 422),
    ]
    for body, expected in cases:
        response = client.post(url, headers=company.headers, json=body)
        assert response.status_code == expected, (body, response.text)
    unknown = client.post(
        _url(company, f"/lines/{uuid.uuid4()}/allocation"),
        headers=company.headers,
        json={"weights": [{"center_id": center, "weight": 1}]},
    )
    assert unknown.status_code == 404


def test_isolation_entre_dossiers(
    client: TestClient,
    make_company: MakeCompany,
    enable_analytics: Callable[[CompanyFixture], None],
) -> None:
    mine, other = make_company(), make_company()
    enable_analytics(mine)
    enable_analytics(other)
    Ledger(client, mine).posted([("605", 100, 0), ("571", 0, 100)], journal="CA")
    line = _lines(client, mine)["items"][0]["line_id"]
    foreign_center = _center(client, other, "X", "Étranger")
    # L'autre dossier ne voit pas le mien, et ne peut pas ventiler ma ligne chez lui.
    assert client.get(_url(mine, "/centers"), headers=other.headers).status_code == 404
    response = client.post(
        _url(other, f"/lines/{line}/allocation"),
        headers=other.headers,
        json={"weights": [{"center_id": foreign_center, "weight": 1}]},
    )
    assert response.status_code == 404
    # Mon centre n'accepte pas un centre d'un autre dossier.
    response = client.post(
        _url(mine, f"/lines/{line}/allocation"),
        headers=mine.headers,
        json={"weights": [{"center_id": foreign_center, "weight": 1}]},
    )
    assert response.status_code == 404
