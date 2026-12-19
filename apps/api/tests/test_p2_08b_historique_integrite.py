"""P2-08b : historique du contrôle d'intégrité (manuel et planifié), en ajout seul."""

import uuid
from collections.abc import Callable
from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from kora.accounting import integrity
from kora.db.tenant import bind_tenant
from kora.models.identity import CompanyMembership
from kora.models.integrity import IntegrityRun
from kora.models.organization import FiscalYear
from kora.tenancy.roles import Role
from kora.worker import tasks
from tests.conftest import CompanyFixture, UserFixture
from tests.ledger_helpers import Ledger

MakeCompany = Callable[..., CompanyFixture]
MakeUser = Callable[..., UserFixture]
VENTE = [("411", 1_180_000, 0), ("701", 0, 1_000_000), ("4431", 0, 180_000)]
LUNDI = date(2026, 12, 14)


def _fiscal_year(ledger: Ledger) -> str:
    years = ledger.client.get(f"{ledger.base}/fiscal-years", headers=ledger.company.headers).json()
    return str(years[0]["id"])


def _runs(ledger: Ledger, headers: dict[str, str] | None = None) -> Any:
    response = ledger.client.get(
        f"{ledger.base}/integrity/runs",
        headers=headers or ledger.company.headers,
        params={"fiscal_year_id": _fiscal_year(ledger)},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _run_now(ledger: Ledger, headers: dict[str, str] | None = None) -> Any:
    return ledger.client.post(
        f"{ledger.base}/integrity/runs",
        headers=headers or ledger.company.headers,
        params={"fiscal_year_id": _fiscal_year(ledger)},
    )


def test_passage_manuel_conserve_et_liste(client: TestClient, make_company: MakeCompany) -> None:
    ledger = Ledger(client, make_company())
    ledger.posted(VENTE, journal="VT", entry_date="2026-02-03", label="Vente")
    assert _runs(ledger) == []
    response = _run_now(ledger)
    assert response.status_code == 201, response.text
    run = response.json()
    assert run["origin"] == "manual"
    assert run["ok"] is True
    assert run["anomaly_count"] == 0
    assert run["requested_by_user_id"] == str(ledger.company.owner.id)
    assert [c["check"] for c in run["checks"]] == [c.value for c in integrity.Check]
    assert _run_now(ledger).status_code == 201
    runs = _runs(ledger)
    assert len(runs) == 2  # deux passages manuels le même jour : tous conservés
    assert runs[1]["id"] == run["id"]  # du plus récent au plus ancien


def test_lecteur_consulte_mais_ne_lance_pas(
    client: TestClient, make_company: MakeCompany, make_user: MakeUser, db: Session
) -> None:
    ledger = Ledger(client, make_company())
    assert _run_now(ledger).status_code == 201
    reader = make_user()
    db.add(
        CompanyMembership(company_id=ledger.company.id, user_id=reader.id, role=Role.PME_LECTEUR)
    )
    db.commit()
    headers = reader.headers(client)
    assert len(_runs(ledger, headers)) == 1
    assert _run_now(ledger, headers).status_code == 403


def test_isolation_entre_dossiers(
    client: TestClient, make_company: MakeCompany, make_user: MakeUser
) -> None:
    victime = Ledger(client, make_company())
    assert _run_now(victime).status_code == 201
    autre = Ledger(client, make_company())
    assert _runs(autre) == []
    # Exercice d'un autre dossier : 404, en lecture comme en exécution.
    params = {"fiscal_year_id": _fiscal_year(victime)}
    url = f"{autre.base}/integrity/runs"
    assert client.get(url, headers=autre.company.headers, params=params).status_code == 404
    assert client.post(url, headers=autre.company.headers, params=params).status_code == 404
    intrus = make_user().headers(client)
    response = client.get(f"{victime.base}/integrity/runs", headers=intrus, params=params)
    assert response.status_code == 404


def test_historique_en_ajout_seul(
    client: TestClient, make_company: MakeCompany, db: Session
) -> None:
    ledger = Ledger(client, make_company())
    run_id = _run_now(ledger).json()["id"]
    bind_tenant(db, ledger.company.id)
    with pytest.raises(ProgrammingError, match="permission denied"):
        db.execute(text("UPDATE integrity_runs SET ok = false WHERE id = :i"), {"i": run_id})
    db.rollback()
    bind_tenant(db, ledger.company.id)
    with pytest.raises(ProgrammingError, match="permission denied"):
        db.execute(text("DELETE FROM integrity_runs WHERE id = :i"), {"i": run_id})
    db.rollback()


def test_passage_planifie_unique_par_jour_et_anomalies_conservees(
    client: TestClient,
    make_company: MakeCompany,
    owner_engine: Engine,
    db: Session,
) -> None:
    company = make_company()
    ledger = Ledger(client, company)
    entry = ledger.posted(VENTE, journal="VT", entry_date="2026-02-03", label="Vente")
    with owner_engine.begin() as conn:
        conn.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(company.id)})
        conn.execute(text("ALTER TABLE journal_lines DISABLE TRIGGER USER"))
        conn.execute(
            text("UPDATE journal_lines SET credit = 1 WHERE entry_id = :e AND line_no = 2"),
            {"e": entry["id"]},
        )
        conn.execute(text("ALTER TABLE journal_lines ENABLE TRIGGER USER"))
    tasks.run_integrity_checks(str(company.id))
    tasks.run_integrity_checks(str(company.id))  # balayage doublé : sans effet

    bind_tenant(db, company.id)
    runs = list(db.scalars(select(IntegrityRun).where(IntegrityRun.tenant_id == company.id)))
    assert len(runs) == 1
    run = runs[0]
    assert run.origin == "scheduled"
    assert run.requested_by_user_id is None
    assert run.ok is False
    counts = {item["check"]: item["count"] for item in run.results}
    assert counts["balanced_entries"] == 1
    assert counts["trial_balance"] == 1


def test_balayage_desactive_par_defaut(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[str] = []
    monkeypatch.setattr(tasks.run_integrity_checks, "send", sent.append)
    tasks.scan_integrity_checks()
    assert sent == []


def test_record_run_planifie_ecarte_le_doublon(
    client: TestClient, make_company: MakeCompany, db: Session
) -> None:
    ledger = Ledger(client, make_company())
    company_id = ledger.company.id
    bind_tenant(db, company_id)
    fiscal_year = db.get_one(FiscalYear, uuid.UUID(_fiscal_year(ledger)))
    results = integrity.check_integrity(db, company_id, fiscal_year)
    first = integrity.record_run(
        db, company_id, fiscal_year, results, run_date=LUNDI, requested_by=None
    )
    second = integrity.record_run(
        db, company_id, fiscal_year, results, run_date=LUNDI, requested_by=None
    )
    db.commit()
    assert first is not None
    assert second is None
