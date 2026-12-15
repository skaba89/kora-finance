"""L5a : revue automatique du dossier — contrôles déterministes, en lecture seule."""

import os
from collections.abc import Callable
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from kora.accounting import review
from kora.db.tenant import bind_tenant
from kora.models.audit import AuditEvent
from kora.models.identity import CompanyMembership
from kora.models.ledger import JournalEntry
from kora.tenancy.roles import Role
from tests.conftest import CompanyFixture, UserFixture
from tests.ledger_helpers import Ledger

MakeCompany = Callable[..., CompanyFixture]
MakeUser = Callable[..., UserFixture]
PDF = b"%PDF-1.7\n" + os.urandom(2048) + b"\n%%EOF\n"


def _fiscal_year(ledger: Ledger) -> str:
    years = ledger.client.get(f"{ledger.base}/fiscal-years", headers=ledger.company.headers).json()
    return str(years[0]["id"])


def _review(ledger: Ledger, headers: dict[str, str] | None = None, **params: Any) -> Any:
    response = ledger.client.get(
        f"{ledger.base}/review",
        headers=headers or ledger.company.headers,
        params={"fiscal_year_id": _fiscal_year(ledger), **params},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _finding(result: Any, rule: str) -> Any:
    return next((f for f in result["findings"] if f["rule"] == rule), None)


def test_dossier_sans_ecriture_aucun_constat(client: TestClient, make_company: MakeCompany) -> None:
    result = _review(Ledger(client, make_company()))
    assert result["findings"] == []
    assert result["settings"] == {
        "draft_age_days": review.DRAFT_AGE_DAYS,
        "outlier_factor": review.OUTLIER_FACTOR,
        "outlier_min_entries": review.OUTLIER_MIN_ENTRIES,
    }


def test_doublons_probables_hors_contre_passations(
    client: TestClient, make_company: MakeCompany
) -> None:
    ledger = Ledger(client, make_company())
    achat = [("601", 250_000, 0), ("401", 0, 250_000)]
    first = ledger.posted(achat, journal="AC", entry_date="2026-03-05", label="Achat de ciment")
    second = ledger.posted(achat, journal="AC", entry_date="2026-03-05", label="  achat de CIMENT ")
    # Même référence, autre date : doublon par référence.
    for day in ("2026-04-02", "2026-04-09"):
        body = ledger.body(
            [("601", 80_000, 0), ("401", 0, 80_000)],
            journal="AC",
            entry_date=day,
            label=f"Gasoil {day}",
        )
        created = client.post(
            f"{ledger.base}/entries",
            headers=ledger.company.headers,
            json={**body, "reference": "FAC-778"},
        )
        assert created.status_code == 201, created.text
        assert ledger.post(created.json()["id"]).status_code == 200
    # Saisie double corrigée par contre-passation : plus un doublon.
    erreur = [("601", 999_000, 0), ("401", 0, 999_000)]
    ledger.posted(erreur, journal="AC", entry_date="2026-05-02", label="Saisie en double")
    doublon = ledger.posted(erreur, journal="AC", entry_date="2026-05-02", label="Saisie en double")
    reversal = client.post(
        f"{ledger.base}/entries/{doublon['id']}/reversal",
        headers=ledger.company.headers,
        json={"entry_date": "2026-05-03"},
    )
    assert reversal.status_code == 201, reversal.text
    # Même montant, autre journal : pas un doublon.
    ledger.posted(
        [("601", 250_000, 0), ("571", 0, 250_000)],
        journal="CA",
        entry_date="2026-03-05",
        label="Achat de ciment",
    )

    finding = _finding(_review(ledger), "duplicate_entries")
    assert finding["severity"] == "attention"
    assert finding["count"] == 2  # deux groupes
    by_group: dict[int, set[str]] = {}
    for entry in finding["entries"]:
        by_group.setdefault(entry["group"], set()).add(entry["id"])
    assert {first["id"], second["id"]} in by_group.values()
    assert all(len(ids) == 2 for ids in by_group.values())
    assert all(e["amount"] in {"250000", "80000"} for e in finding["entries"])


def test_soldes_anormaux_caisse_fournisseur_client(
    client: TestClient, make_company: MakeCompany
) -> None:
    ledger = Ledger(client, make_company())
    ledger.posted([("601", 500_000, 0), ("571", 0, 500_000)], journal="CA", entry_date="2026-02-01")
    ledger.posted([("401", 120_000, 0), ("521", 0, 120_000)], journal="BQ", entry_date="2026-02-02")
    ledger.posted([("521", 70_000, 0), ("411", 0, 70_000)], journal="BQ", entry_date="2026-02-03")
    # Avances : 409 débiteur et 419 créditeur sont normaux.
    ledger.posted([("409", 30_000, 0), ("521", 0, 30_000)], journal="BQ", entry_date="2026-02-04")
    ledger.posted([("521", 40_000, 0), ("419", 0, 40_000)], journal="BQ", entry_date="2026-02-05")

    result = _review(ledger)
    assert result["findings"][0]["rule"] == "cash_credit_balance"  # le plus grave d'abord
    cash = _finding(result, "cash_credit_balance")
    assert cash["severity"] == "important"
    assert [(a["number"], a["balance"]) for a in cash["accounts"]] == [("571", "-500000")]
    supplier = _finding(result, "supplier_debit_balance")
    assert [(a["number"], a["balance"]) for a in supplier["accounts"]] == [("401", "120000")]
    customer = _finding(result, "customer_credit_balance")
    assert [(a["number"], a["balance"]) for a in customer["accounts"]] == [("411", "-70000")]

    # Avant la date de la sortie de caisse : rien à signaler sur la caisse.
    assert _finding(_review(ledger, date_to="2026-01-31"), "cash_credit_balance") is None


def test_brouillons_anciens_pieces_manquantes_et_montants_atypiques(
    client: TestClient, make_company: MakeCompany
) -> None:
    ledger = Ledger(client, make_company())
    old = ledger.create(
        [("601", 10_000, 0), ("571", 0, 10_000)], entry_date="2026-01-10", label="Vieux brouillon"
    )
    assert old.status_code == 201
    assert (
        ledger.create([("601", 10_000, 0), ("571", 0, 10_000)], entry_date="2026-03-25").status_code
        == 201
    )
    capital = ledger.posted(
        [("521", 90_000_000, 0), ("101", 0, 90_000_000)], journal="AN", entry_date="2026-01-01"
    )
    for day in range(1, 21):
        ledger.posted(
            [("521", 100_000, 0), ("701", 0, 100_000)],
            journal="VT",
            entry_date=f"2026-02-{day:02d}",
            label=f"Vente {day}",
        )
    gros = ledger.posted(
        [("521", 5_000_000, 0), ("701", 0, 5_000_000)],
        journal="VT",
        entry_date="2026-03-01",
        label="Grosse vente",
    )
    attached = client.post(
        f"{ledger.base}/entries/{gros['id']}/attachments",
        params={"filename": "facture.pdf"},
        content=PDF,
        headers={**ledger.company.headers, "Content-Type": "application/pdf"},
    )
    assert attached.status_code == 201, attached.text

    result = _review(ledger, date_to="2026-03-31")
    drafts = _finding(result, "old_drafts")
    assert drafts["count"] == 1
    assert [e["id"] for e in drafts["entries"]] == [old.json()["id"]]
    assert drafts["entries"][0]["status"] == "DRAFT"

    missing = _finding(result, "missing_attachment")
    # Vingt ventes sans pièce ; les à-nouveaux et la vente justifiée sont exclus.
    assert missing["count"] == 20
    assert missing["limit"] == review.MAX_ITEMS
    ids = {e["id"] for e in missing["entries"]}
    assert capital["id"] not in ids
    assert gros["id"] not in ids

    unusual = _finding(result, "unusual_amount")
    assert unusual["count"] == 1
    assert unusual["entries"][0]["id"] == gros["id"]
    assert unusual["entries"][0]["amount"] == "5000000"


def test_lecture_seule_droits_et_isolation(
    client: TestClient, db: Session, make_company: MakeCompany, make_user: MakeUser
) -> None:
    ledger = Ledger(client, make_company())
    ledger.posted([("601", 500_000, 0), ("571", 0, 500_000)], journal="CA", entry_date="2026-02-01")
    bind_tenant(db, ledger.company.id)
    before = (
        db.scalar(select(func.count()).select_from(AuditEvent)),
        db.scalar(select(func.count()).select_from(JournalEntry)),
    )
    db.commit()

    # Un lecteur peut consulter la revue (lecture des écritures).
    reader = make_user()
    db.add(
        CompanyMembership(company_id=ledger.company.id, user_id=reader.id, role=Role.PME_LECTEUR)
    )
    db.commit()
    assert _finding(_review(ledger, headers=reader.headers(client)), "cash_credit_balance")

    bind_tenant(db, ledger.company.id)
    after = (
        db.scalar(select(func.count()).select_from(AuditEvent)),
        db.scalar(select(func.count()).select_from(JournalEntry)),
    )
    assert after == before  # rien n'est écrit

    other = Ledger(client, make_company())
    response = client.get(
        f"{other.base}/review",
        headers=other.company.headers,
        params={"fiscal_year_id": _fiscal_year(ledger)},
    )
    assert response.status_code == 404
    period = client.get(
        f"{ledger.base}/review",
        headers=ledger.company.headers,
        params={"fiscal_year_id": _fiscal_year(ledger), "date_to": "2030-01-01"},
    )
    assert period.status_code == 422
