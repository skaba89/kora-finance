"""P2-08 : contrôle d'intégrité des données d'un exercice, en lecture seule.

Les anomalies ne peuvent pas être produites par l'application (déclencheurs PostgreSQL) :
elles sont simulées avec les droits propriétaire, déclencheurs désactivés, comme une
intervention directe en base ou une restauration incomplète.
"""

import uuid
from collections.abc import Callable
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from kora.accounting import integrity
from kora.db.tenant import bind_tenant
from kora.models.organization import FiscalYear
from tests.conftest import CompanyFixture, UserFixture
from tests.ledger_helpers import Ledger

MakeCompany = Callable[..., CompanyFixture]
MakeUser = Callable[..., UserFixture]
VENTE = [("411", 1_180_000, 0), ("701", 0, 1_000_000), ("4431", 0, 180_000)]


def _fiscal_year(ledger: Ledger) -> str:
    years = ledger.client.get(f"{ledger.base}/fiscal-years", headers=ledger.company.headers).json()
    return str(years[0]["id"])


def _integrity(ledger: Ledger, headers: dict[str, str] | None = None) -> Any:
    response = ledger.client.get(
        f"{ledger.base}/integrity",
        headers=headers or ledger.company.headers,
        params={"fiscal_year_id": _fiscal_year(ledger)},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _check(result: Any, name: str) -> Any:
    return next(c for c in result["checks"] if c["check"] == name)


def _tamper(owner_engine: Engine, company_id: uuid.UUID, sql: str, **params: object) -> None:
    with owner_engine.begin() as conn:
        conn.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(company_id)})
        conn.execute(text("ALTER TABLE journal_entries DISABLE TRIGGER USER"))
        conn.execute(text("ALTER TABLE journal_lines DISABLE TRIGGER USER"))
        conn.execute(text(sql), params)
        conn.execute(text("ALTER TABLE journal_entries ENABLE TRIGGER USER"))
        conn.execute(text("ALTER TABLE journal_lines ENABLE TRIGGER USER"))


def test_dossier_sain_tous_les_controles_passent(
    client: TestClient, make_company: MakeCompany
) -> None:
    ledger = Ledger(client, make_company())
    for day in ("2026-02-03", "2026-02-10", "2026-03-01"):
        ledger.posted(VENTE, journal="VT", entry_date=day, label=f"Vente {day}")
    ledger.create(VENTE, journal="VT", entry_date="2026-03-02", label="Brouillon")
    result = _integrity(ledger)
    assert result["ok"] is True
    assert [c["check"] for c in result["checks"]] == [c.value for c in integrity.Check]
    assert all(c["count"] == 0 and c["samples"] == [] for c in result["checks"])
    # Lignage exposé pour chaque contrôle.
    assert _check(result, "numbering")["sources"] == [
        "journal_entries",
        "journals",
        "journal_sequences",
    ]


def test_ligne_falsifiee_desequilibre_ecriture_et_balance(
    client: TestClient, make_company: MakeCompany, owner_engine: Engine
) -> None:
    company = make_company()
    ledger = Ledger(client, company)
    entry = ledger.posted(VENTE, journal="VT", entry_date="2026-02-03", label="Vente")
    _tamper(
        owner_engine,
        company.id,
        "UPDATE journal_lines SET credit = 900000 WHERE entry_id = :e AND credit = 1000000",
        e=entry["id"],
    )
    result = _integrity(ledger)
    assert result["ok"] is False
    balanced = _check(result, "balanced_entries")
    assert balanced["count"] == 1
    assert balanced["samples"] == [{"id": entry["id"], "detail": "débit 1180000, crédit 1080000"}]
    assert _check(result, "trial_balance")["count"] == 1
    assert _check(result, "line_amounts")["count"] == 0


def test_date_hors_exercice(
    client: TestClient, make_company: MakeCompany, owner_engine: Engine
) -> None:
    company = make_company()
    ledger = Ledger(client, company)
    entry = ledger.posted(VENTE, journal="VT", entry_date="2026-02-03", label="Vente")
    _tamper(
        owner_engine,
        company.id,
        "UPDATE journal_entries SET entry_date = '2027-01-15' WHERE id = :e",
        e=entry["id"],
    )
    dates = _check(_integrity(ledger), "entry_dates")
    assert dates["count"] == 1
    assert dates["samples"][0]["detail"].startswith("datée du 2027-01-15")


def test_ligne_a_double_sens(
    client: TestClient, make_company: MakeCompany, owner_engine: Engine
) -> None:
    """La contrainte CHECK `ck_journal_lines_one_side` interdit déjà ce cas : elle est
    retirée dans une transaction annulée à la fin, qui ne laisse aucune trace en base."""
    company = make_company()
    ledger = Ledger(client, company)
    entry = ledger.posted(VENTE, journal="VT", entry_date="2026-02-03", label="Vente")
    year = uuid.UUID(_fiscal_year(ledger))
    with owner_engine.connect() as conn:
        transaction = conn.begin()
        try:
            conn.execute(
                text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(company.id)}
            )
            conn.execute(text("ALTER TABLE journal_lines DISABLE TRIGGER USER"))
            conn.execute(
                text("ALTER TABLE journal_lines DROP CONSTRAINT ck_journal_lines_one_side")
            )
            conn.execute(
                text(
                    "UPDATE journal_lines SET debit = 5, credit = 5"
                    " WHERE entry_id = :e AND line_no = 3"
                ),
                {"e": entry["id"]},
            )
            session = Session(bind=conn)
            # Une session Kora réapplique son propre tenant à l'ouverture (RLS).
            bind_tenant(session, company.id)
            fiscal_year = session.get_one(FiscalYear, year)
            results = {
                r.check: r for r in integrity.check_integrity(session, company.id, fiscal_year)
            }
        finally:
            transaction.rollback()
    line_amounts = results[integrity.Check.LINE_AMOUNTS]
    assert line_amounts.count == 1
    assert line_amounts.samples[0].detail == "ligne 3 : débit 5, crédit 5"


def test_trou_de_numerotation_detecte(
    client: TestClient, make_company: MakeCompany, owner_engine: Engine
) -> None:
    company = make_company()
    ledger = Ledger(client, company)
    entries = [
        ledger.posted(VENTE, journal="VT", entry_date=f"2026-02-0{i}", label=f"Vente {i}")
        for i in range(1, 4)
    ]
    assert _check(_integrity(ledger), "numbering")["count"] == 0
    _tamper(
        owner_engine,
        company.id,
        "UPDATE journal_entries SET number = 7 WHERE id = :e",
        e=entries[1]["id"],
    )
    numbering = _check(_integrity(ledger), "numbering")
    assert numbering["count"] == 1
    detail = numbering["samples"][0]["detail"]
    assert detail.startswith("journal VT : ")
    assert "numérotation de 1 à 7 pour 3 numéro(s)" in detail
    assert "compteur 3 < numéro 7" in detail


def test_isolation_et_dossier_d_un_autre(
    client: TestClient, make_company: MakeCompany, make_user: MakeUser, owner_engine: Engine
) -> None:
    victime = make_company()
    ledger_victime = Ledger(client, victime)
    entry = ledger_victime.posted(VENTE, journal="VT", entry_date="2026-02-03", label="Vente")
    _tamper(
        owner_engine,
        victime.id,
        "UPDATE journal_lines SET credit = 1 WHERE entry_id = :e AND line_no = 2",
        e=entry["id"],
    )
    autre = Ledger(client, make_company())
    # Les anomalies d'un dossier n'apparaissent jamais dans un autre.
    assert _integrity(autre)["ok"] is True
    # Exercice d'un autre dossier : 404 (aucune fuite d'existence).
    response = client.get(
        f"{autre.base}/integrity",
        headers=autre.company.headers,
        params={"fiscal_year_id": _fiscal_year(ledger_victime)},
    )
    assert response.status_code == 404
    # Utilisateur étranger au dossier : 404.
    intrus = make_user().headers(client)
    response = client.get(
        f"{ledger_victime.base}/integrity",
        headers=intrus,
        params={"fiscal_year_id": _fiscal_year(ledger_victime)},
    )
    assert response.status_code == 404
