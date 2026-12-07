"""V07e : saisonnalité des budgets (profil mensuel versionné, audité, isolé)."""

from collections.abc import Callable
from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, update
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from kora.accounting.budget_pacing import prorata_budget
from kora.accounting.budget_phasing import month_spans, monthly_budgets, phased_prorata
from kora.db.tenant import bind_tenant
from kora.models.audit import AuditEvent
from kora.models.budgets import ExpenseBudgetPhasing
from tests.conftest import CompanyFixture
from tests.ledger_helpers import Ledger, account_id

MakeCompany = Callable[..., CompanyFixture]
START, END = date(2026, 1, 1), date(2026, 12, 31)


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
    months = len(
        client.get(
            f"{ledger.base}/budget-actuals/monthly",
            headers=company.headers,
            params={"fiscal_year_id": year["id"]},
        ).json()["months"]
    )
    return {"ledger": ledger, "year": year, "budget": created.json()["id"], "months": months}


def _phase(
    client: TestClient,
    company: CompanyFixture,
    ctx: dict[str, Any],
    weights: list[int],
    expected: int,
) -> Any:
    return client.post(
        f"{ctx['ledger'].base}/budgets/{ctx['budget']}/phasings",
        headers=company.headers,
        json={"weights": weights, "expected_version": expected},
    )


def test_repartition_mensuelle_exacte_et_prorata_saisonnier() -> None:
    spans = month_spans(START, END)
    assert len(spans) == 12
    assert spans[1] == (date(2026, 2, 1), date(2026, 2, 28))
    # Exercice décalé : premier et dernier mois coupés à l'exercice.
    assert month_spans(date(2025, 7, 15), date(2026, 7, 14))[0] == (
        date(2025, 7, 15),
        date(2025, 7, 31),
    )
    # Profil : tout en janvier et décembre, total exact à l'unité près.
    weights = [1] + [0] * 10 + [1]
    assert monthly_budgets(1001, weights, start=START, end=END) == (501,) + (0,) * 10 + (500,)
    linear = monthly_budgets(365, None, start=START, end=END)
    assert linear[:2] == (31, 28)
    assert sum(linear) == 365
    # Prorata saisonnier : janvier échu → 501 ; mi-décembre → 501 + 500 × 15/31.
    assert phased_prorata(1001, weights, start=START, end=END, as_of=date(2026, 1, 31)) == 501
    assert phased_prorata(1001, weights, start=START, end=END, as_of=date(2026, 6, 30)) == 501
    assert phased_prorata(1001, weights, start=START, end=END, as_of=date(2026, 12, 15)) == 742
    assert phased_prorata(1001, weights, start=START, end=END, as_of=date(2027, 1, 1)) == 1001
    assert phased_prorata(1001, weights, start=START, end=END, as_of=date(2025, 12, 31)) == 0
    # Sans profil : prorata linéaire V07d à l'identique.
    for as_of in (date(2026, 1, 1), date(2026, 3, 1), date(2026, 8, 17)):
        assert phased_prorata(1000, None, start=START, end=END, as_of=as_of) == prorata_budget(
            1000, start=START, end=END, as_of=as_of
        )
    with pytest.raises(ValueError, match="incompatible"):
        monthly_budgets(100, [1, 1], start=START, end=END)


def test_profil_versionne_audite_et_applique(
    client: TestClient, db: Session, make_company: MakeCompany
) -> None:
    company = make_company()
    ctx = _setup(client, company, amount="1200")
    n = ctx["months"]
    year = ctx["year"]
    base = ctx["ledger"].base
    # Charge de 300 au premier jour : linéaire ⇒ « en avance ».
    ctx["ledger"].posted(
        [("601", 300, 0), ("571", 0, 300)], journal="AC", entry_date=year["start_date"]
    )
    params = {"fiscal_year_id": year["id"], "as_of": year["start_date"]}
    [before] = client.get(f"{base}/budget-actuals", headers=company.headers, params=params).json()
    assert (before["pace"], before["phasing_version"]) == ("ahead", 0)

    # Profil : la moitié du budget au premier mois.
    weights = [n - 1] + [1] * (n - 1)
    created = _phase(client, company, ctx, weights, 0)
    assert created.status_code == 201, created.text
    assert created.json() == {"version": 1}
    stale = _phase(client, company, ctx, [1] * n, 0)
    assert stale.status_code == 409

    [after] = client.get(f"{base}/budget-actuals", headers=company.headers, params=params).json()
    assert after["phasing_version"] == 1
    # 600 au premier mois ; au premier jour, 600 × 1/31 (ou moins si mois partiel).
    assert int(after["prorata_budget"]) > int(before["prorata_budget"])
    end_of_first = client.get(
        f"{base}/budget-actuals/monthly",
        headers=company.headers,
        params={"fiscal_year_id": year["id"]},
    ).json()
    [row] = end_of_first["rows"]
    assert (row["phasing_version"], row["weights"]) == (1, weights)
    assert row["months"][0]["budget"] == "600"
    assert sum(int(m["budget"]) for m in row["months"]) == 1200

    # Une révision du montant conserve le profil.
    revised = client.post(
        f"{base}/budgets/{ctx['budget']}/revisions",
        headers=company.headers,
        json={"amount": "2400", "reason": "Extension du périmètre", "expected_revision": 0},
    )
    assert revised.status_code == 201
    [row] = client.get(
        f"{base}/budget-actuals/monthly",
        headers=company.headers,
        params={"fiscal_year_id": year["id"]},
    ).json()["rows"]
    assert row["months"][0]["budget"] == "1200"

    bind_tenant(db, company.id)
    event = db.scalars(
        select(AuditEvent).where(
            AuditEvent.tenant_id == company.id, AuditEvent.action == "expense_budget.phased"
        )
    ).one()
    assert event.payload == {"version": 1, "weights": weights}


def test_profil_refuse_si_invalide_ou_etranger(
    client: TestClient, make_company: MakeCompany
) -> None:
    company, other = make_company(), make_company()
    ctx = _setup(client, company)
    n = ctx["months"]
    for weights, expected in (
        ([0] * n, 422),  # aucun poids non nul
        ([1] * (n + 1), 422),  # pas un poids par mois
        ([-1] + [1] * (n - 1), 422),
        ([1_000_001] + [1] * (n - 1), 422),
        ([], 422),
    ):
        response = _phase(client, company, ctx, weights, 0)
        assert response.status_code == expected, (weights, response.text)
    foreign = client.post(
        f"/api/v1/companies/{other.id}/budgets/{ctx['budget']}/phasings",
        headers=other.headers,
        json={"weights": [1] * n, "expected_version": 0},
    )
    assert foreign.status_code == 404


def test_le_runtime_ne_modifie_ni_ne_supprime_un_profil(
    client: TestClient, db: Session, make_company: MakeCompany
) -> None:
    company = make_company()
    ctx = _setup(client, company)
    assert _phase(client, company, ctx, [1] * ctx["months"], 0).status_code == 201
    bind_tenant(db, company.id)
    for statement in (
        update(ExpenseBudgetPhasing).values(version=9),
        delete(ExpenseBudgetPhasing),
    ):
        with pytest.raises(ProgrammingError, match="permission denied"):
            db.execute(statement)
        db.rollback()
        bind_tenant(db, company.id)
