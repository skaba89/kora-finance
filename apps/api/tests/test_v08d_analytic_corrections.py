"""V08d : correction versionnée des ventilations analytiques (initiale conservée)."""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, update
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from kora.db.tenant import bind_tenant
from kora.models.analytics import (
    AnalyticAllocation,
    AnalyticAllocationCorrection,
    AnalyticCorrectionShare,
)
from kora.models.audit import AuditEvent
from kora.models.identity import User
from kora.models.ledger import JournalLine
from kora.tenancy.module_admin import bind_module_client
from kora.tenancy.module_config import set_module_override
from kora.tenancy.modules import Module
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


def _year(client: TestClient, company: CompanyFixture) -> str:
    years = client.get(f"/api/v1/companies/{company.id}/fiscal-years", headers=company.headers)
    return str(years.json()[0]["id"])


def _center(client: TestClient, company: CompanyFixture, code: str) -> str:
    response = client.post(
        _url(company, "/centers"), headers=company.headers, json={"code": code, "label": code}
    )
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def _setup(
    client: TestClient, company: CompanyFixture, enable: Callable[[CompanyFixture], None]
) -> dict[str, Any]:
    enable(company)
    Ledger(client, company).posted([("605", 1001, 0), ("571", 0, 1001)], journal="CA")
    a, b, c = (_center(client, company, code) for code in ("ATL", "BTQ", "SIEGE"))
    lines = client.get(
        _url(company, "/lines"),
        headers=company.headers,
        params={"fiscal_year_id": _year(client, company)},
    ).json()["items"]
    line = lines[0]["line_id"]
    first = client.post(
        _url(company, f"/lines/{line}/allocation"),
        headers=company.headers,
        json={"weights": [{"center_id": a, "weight": 2}, {"center_id": b, "weight": 1}]},
    )
    assert first.status_code == 201, first.text
    assert first.json()["version"] == 0
    return {"line": line, "a": a, "b": b, "c": c}


def _correct(
    client: TestClient, company: CompanyFixture, line: str, weights: dict[str, int], **extra: Any
) -> Any:
    return client.post(
        _url(company, f"/lines/{line}/allocation/corrections"),
        headers=company.headers,
        json={
            "weights": [{"center_id": k, "weight": v} for k, v in weights.items()],
            "reason": extra.get("reason", "Erreur d'imputation du centre"),
            "expected_version": extra.get("expected_version", 0),
        },
    )


def test_correction_versionnee_totaux_et_initiale_conservee(
    client: TestClient,
    db: Session,
    make_company: MakeCompany,
    enable_analytics: Callable[[CompanyFixture], None],
) -> None:
    company = make_company()
    ctx = _setup(client, company, enable_analytics)
    line, a, b, c = ctx["line"], ctx["a"], ctx["b"], ctx["c"]

    corrected = _correct(client, company, line, {a: 1, c: 1})
    assert corrected.status_code == 201, corrected.text
    body = corrected.json()
    assert body["version"] == 1
    # 1001 / 2 : plus forts restes, total conservé à l'unité.
    assert {s["center_id"]: s["amount"] for s in body["shares"]} == {
        min(a, c): "501",
        max(a, c): "500",
    }
    stale = _correct(client, company, line, {b: 1}, expected_version=0)
    assert stale.status_code == 409

    listed = client.get(
        _url(company, "/lines"),
        headers=company.headers,
        params={"fiscal_year_id": _year(client, company)},
    ).json()["items"]
    assert [(item["allocated"], item["version"]) for item in listed] == [(True, 1)]
    read = client.get(_url(company, f"/lines/{line}/allocation"), headers=company.headers).json()
    assert read["version"] == 1
    assert {s["center_id"] for s in read["shares"]} == {a, c}

    totals = client.get(
        _url(company, "/totals"),
        headers=company.headers,
        params={"fiscal_year_id": _year(client, company)},
    ).json()
    assert {t["code"]: t["amount"] for t in totals} == {
        "ATL": "501" if a < c else "500",
        "SIEGE": "500" if a < c else "501",
    }

    second = _correct(client, company, line, {b: 1}, expected_version=1)
    assert second.status_code == 201
    assert second.json()["version"] == 2
    totals = client.get(
        _url(company, "/totals"),
        headers=company.headers,
        params={"fiscal_year_id": _year(client, company)},
    ).json()
    assert [(t["code"], t["amount"]) for t in totals] == [("BTQ", "1001")]

    bind_tenant(db, company.id)
    # Ventilation initiale intacte, grand livre intact, deux corrections auditées.
    initial = dict(
        db.execute(
            select(AnalyticAllocation.center_id, AnalyticAllocation.amount).where(
                AnalyticAllocation.line_id == uuid.UUID(line)
            )
        ).all()
    )
    assert initial == {uuid.UUID(a): 667, uuid.UUID(b): 334}
    assert db.get_one(JournalLine, uuid.UUID(line)).debit == 1001
    events = db.scalars(
        select(AuditEvent)
        .where(
            AuditEvent.tenant_id == company.id,
            AuditEvent.action == "analytic_allocation.corrected",
        )
        .order_by(AuditEvent.seq)
    ).all()
    assert [e.payload["version"] for e in events] == [1, 2]
    assert events[1].payload["to"] == {b: 1001}


def test_correction_refusee_si_invalide(
    client: TestClient,
    make_company: MakeCompany,
    enable_analytics: Callable[[CompanyFixture], None],
) -> None:
    company = make_company()
    ctx = _setup(client, company, enable_analytics)
    line, a, b = ctx["line"], ctx["a"], ctx["b"]
    assert _correct(client, company, line, {a: 2, b: 1}).status_code == 422  # identique
    assert _correct(client, company, line, {a: 1}, reason="ab").status_code == 422
    assert _correct(client, company, line, {str(uuid.uuid4()): 1}).status_code == 404
    assert _correct(client, company, str(uuid.uuid4()), {a: 1}).status_code == 404
    # Ligne non ventilée : la correction n'est pas une ventilation initiale.
    Ledger(client, company).posted([("605", 50, 0), ("571", 0, 50)], journal="CA")
    pending = client.get(
        _url(company, "/lines"),
        headers=company.headers,
        params={"fiscal_year_id": _year(client, company), "pending_only": True},
    ).json()["items"]
    assert _correct(client, company, pending[0]["line_id"], {a: 1}).status_code == 422


def test_isolation_et_module_inactif(
    client: TestClient,
    make_company: MakeCompany,
    enable_analytics: Callable[[CompanyFixture], None],
) -> None:
    mine, other, disabled = make_company(), make_company(), make_company()
    ctx = _setup(client, mine, enable_analytics)
    enable_analytics(other)
    foreign = _center(client, other, "X")
    assert _correct(client, other, ctx["line"], {foreign: 1}).status_code == 404
    assert _correct(client, mine, ctx["line"], {foreign: 1}).status_code == 404
    assert _correct(client, disabled, ctx["line"], {ctx["a"]: 1}).status_code == 403


def test_le_runtime_ne_modifie_ni_ne_supprime_une_correction(
    client: TestClient,
    db: Session,
    make_company: MakeCompany,
    enable_analytics: Callable[[CompanyFixture], None],
) -> None:
    company = make_company()
    ctx = _setup(client, company, enable_analytics)
    assert _correct(client, company, ctx["line"], {ctx["c"]: 1}).status_code == 201
    bind_tenant(db, company.id)
    for statement in (
        update(AnalyticAllocationCorrection).values(reason="falsifié"),
        delete(AnalyticAllocationCorrection),
        update(AnalyticCorrectionShare).values(amount=0),
        delete(AnalyticCorrectionShare),
    ):
        with pytest.raises(ProgrammingError, match="permission denied"):
            db.execute(statement)
        db.rollback()
        bind_tenant(db, company.id)
