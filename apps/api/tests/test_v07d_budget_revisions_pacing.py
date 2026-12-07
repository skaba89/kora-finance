"""V07d : révision auditée des budgets, rythme de consommation et réalisé mensuel."""

from collections.abc import Callable
from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, update
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from kora.accounting.budget_pacing import BudgetPace, exercise_months, pace, prorata_budget
from kora.db.tenant import bind_tenant
from kora.models.audit import AuditEvent
from kora.models.budgets import ExpenseBudget, ExpenseBudgetRevision
from tests.conftest import CompanyFixture
from tests.ledger_helpers import Ledger, account_id

MakeCompany = Callable[..., CompanyFixture]


def _setup(client: TestClient, company: CompanyFixture, amount: str = "1200") -> dict[str, Any]:
    ledger = Ledger(client, company)
    year = client.get(f"{ledger.base}/fiscal-years", headers=company.headers).json()[0]
    account = account_id(client, ledger.base, company.headers, "601")
    created = client.post(
        f"{ledger.base}/budgets",
        headers=company.headers,
        json={"fiscal_year_id": year["id"], "account_id": account, "amount": amount},
    )
    assert created.status_code == 201, created.text
    return {"ledger": ledger, "year": year, "account": account, "budget": created.json()["id"]}


def _actuals(client: TestClient, company: CompanyFixture, ctx: dict[str, Any], **params: str):  # type: ignore[no-untyped-def]
    response = client.get(
        f"{ctx['ledger'].base}/budget-actuals",
        headers=company.headers,
        params={"fiscal_year_id": ctx["year"]["id"], **params},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_prorata_lineaire_en_jours_et_rythme() -> None:
    start, end = date(2026, 1, 1), date(2026, 12, 31)
    assert prorata_budget(365, start=start, end=end, as_of=date(2025, 12, 31)) == 0
    assert prorata_budget(365, start=start, end=end, as_of=date(2026, 1, 1)) == 1
    assert prorata_budget(365, start=start, end=end, as_of=date(2026, 3, 1)) == 60
    assert prorata_budget(365, start=start, end=end, as_of=date(2027, 6, 1)) == 365
    assert prorata_budget(1000, start=start, end=end, as_of=date(2026, 1, 1)) == 2  # 2,73 → 2
    assert pace(budget=100, actual=101, prorata=50) is BudgetPace.EXCEEDED
    assert pace(budget=100, actual=60, prorata=50) is BudgetPace.AHEAD
    assert pace(budget=100, actual=50, prorata=50) is BudgetPace.ON_TRACK
    assert exercise_months(date(2025, 11, 1), date(2026, 2, 28)) == (
        "2025-11",
        "2025-12",
        "2026-01",
        "2026-02",
    )
    with pytest.raises(ValueError, match="invalide"):
        prorata_budget(-1, start=start, end=end, as_of=start)


def test_revision_auditee_concurrence_et_montant_courant(
    client: TestClient, db: Session, make_company: MakeCompany
) -> None:
    company = make_company()
    ctx = _setup(client, company, amount="1200")
    path = f"{ctx['ledger'].base}/budgets/{ctx['budget']}/revisions"
    first = client.post(
        path,
        headers=company.headers,
        json={"amount": "1500", "reason": "Hausse du prix du carburant", "expected_revision": 0},
    )
    assert first.status_code == 201, first.text
    assert first.json() == {"revision": 1}
    # Révision fondée sur un état périmé : refusée, rien n'est écrit.
    stale = client.post(
        path,
        headers=company.headers,
        json={"amount": "900", "reason": "Autre", "expected_revision": 0},
    )
    assert stale.status_code == 409, stale.text
    second = client.post(
        path,
        headers=company.headers,
        json={"amount": "1400", "reason": "Ajustement après négociation", "expected_revision": 1},
    )
    assert second.json() == {"revision": 2}

    [row] = _actuals(client, company, ctx)
    assert (row["budget"], row["revision"], row["budget_id"]) == ("1400", 2, ctx["budget"])

    bind_tenant(db, company.id)
    original = db.scalars(select(ExpenseBudget).where(ExpenseBudget.tenant_id == company.id)).one()
    assert original.amount == 1200  # montant initial conservé
    events = db.scalars(
        select(AuditEvent)
        .where(AuditEvent.tenant_id == company.id, AuditEvent.action == "expense_budget.revised")
        .order_by(AuditEvent.seq)
    ).all()
    assert [e.payload for e in events] == [
        {"revision": 1, "from": 1200, "to": 1500, "reason": "Hausse du prix du carburant"},
        {"revision": 2, "from": 1500, "to": 1400, "reason": "Ajustement après négociation"},
    ]


def test_revision_refusee_si_invalide_etrangere_ou_lecteur(
    client: TestClient, make_company: MakeCompany
) -> None:
    mine, other = make_company(), make_company()
    ctx = _setup(client, mine)
    path = f"{ctx['ledger'].base}/budgets/{ctx['budget']}/revisions"
    body = {"amount": "10", "reason": "Motif valable", "expected_revision": 0}
    for invalid in (
        {**body, "reason": "ab"},
        {**body, "amount": "-1"},
        {**body, "amount": "1.5"},
        {**body, "expected_revision": -1},
        {**body, "inconnu": 1},
    ):
        assert client.post(path, headers=mine.headers, json=invalid).status_code == 422, invalid
    assert client.post(path, headers=other.headers, json=body).status_code == 404
    other_path = f"/api/v1/companies/{other.id}/budgets/{ctx['budget']}/revisions"
    assert client.post(other_path, headers=other.headers, json=body).status_code == 404


def test_rythme_et_realise_mensuel(client: TestClient, make_company: MakeCompany) -> None:
    company = make_company()
    ctx = _setup(client, company, amount="1200")
    year = ctx["year"]
    ledger = ctx["ledger"]
    ledger.posted([("601", 300, 0), ("571", 0, 300)], journal="AC", entry_date=year["start_date"])
    ledger.create([("601", 999, 0), ("571", 0, 999)], journal="AC")  # brouillon ignoré

    start = date.fromisoformat(year["start_date"])
    # Au premier jour de l'exercice, le prorata est minime : 300 > prorata ⇒ en avance.
    [early] = _actuals(client, company, ctx, as_of=start.isoformat())
    assert early["pace"] == "ahead"
    assert int(early["prorata_budget"]) < 300
    # En fin d'exercice, 300 sur 1 200 : conforme.
    [late] = _actuals(client, company, ctx, as_of=year["end_date"])
    assert (late["prorata_budget"], late["pace"]) == ("1200", "on_track")

    monthly = client.get(
        f"{ledger.base}/budget-actuals/monthly",
        headers=company.headers,
        params={"fiscal_year_id": year["id"]},
    )
    assert monthly.status_code == 200, monthly.text
    data = monthly.json()
    assert data["months"][0] == f"{start.year:04d}-{start.month:02d}"
    [row] = data["rows"]
    assert row["account_id"] == ctx["account"]
    first = row["months"][0]
    assert (first["month"], first["actual"]) == (data["months"][0], "300")
    assert all(m["actual"] == "0" for m in row["months"][1:])
    assert len(row["months"]) == len(data["months"])


def test_le_runtime_ne_modifie_ni_ne_supprime_une_revision(
    client: TestClient, db: Session, make_company: MakeCompany
) -> None:
    company = make_company()
    ctx = _setup(client, company)
    client.post(
        f"{ctx['ledger'].base}/budgets/{ctx['budget']}/revisions",
        headers=company.headers,
        json={"amount": "1", "reason": "Réduction", "expected_revision": 0},
    )
    bind_tenant(db, company.id)
    for statement in (
        update(ExpenseBudgetRevision).values(amount=2),
        delete(ExpenseBudgetRevision),
    ):
        with pytest.raises(ProgrammingError, match="permission denied"):
            db.execute(statement)
        db.rollback()
        bind_tenant(db, company.id)
