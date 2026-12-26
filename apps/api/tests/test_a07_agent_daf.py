"""A07 — agent DAF et trésorerie : rapport interne hebdomadaire.

Recette :
- les chiffres du rapport sont exactement ceux de Kora (tableau de bord, pilotage F05d,
  indicateurs de créances/dettes, prévision 3E), en chaînes, chaque section avec sa
  source ;
- constats factuels : brouillon non validé, compte de trésorerie négatif ;
- variations calculées depuis le rapport précédent du dossier ;
- exécution le lundi seulement, une par semaine, aucun appel de modèle ; prise de
  connaissance sans effet ; un rapport plus récent rend le précédent périmé ;
- orchestrateur coupé ou revue du lundi non choisie : aucune exécution.

Le lundi 28 décembre 2026 (exercice 2026 en cours) sert de date de référence.
"""

from collections.abc import Callable, Iterator
from datetime import date, timedelta

import pytest
import time_machine
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.accounting import dashboard
from kora.ai.agents import executor, finance_report
from kora.core.config import get_settings
from kora.db.tenant import bind_tenant
from kora.models.agents import AiAgentProposal, AiAgentRun, RunStatus
from kora.models.common import utcnow
from kora.sales.collections import receivables_kpis
from tests.conftest import CompanyFixture
from tests.ledger_helpers import Ledger
from tests.test_ai_automatismes import module_ia  # noqa: F401  (fixture)

MakeCompany = Callable[..., CompanyFixture]
SetModule = Callable[[CompanyFixture, bool], None]
LUNDI = date(2026, 12, 28)


@pytest.fixture(autouse=True)
def _orchestrateur(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "ai_agents_enabled", True)
    monkeypatch.setattr(settings, "ai_agents_window_start_hour", 0)
    monkeypatch.setattr(settings, "ai_agents_window_end_hour", 24)


@pytest.fixture
def dossier(
    client: TestClient,
    make_company: MakeCompany,
    module_ia: SetModule,  # noqa: F811
) -> CompanyFixture:
    company = make_company()
    module_ia(company, True)
    response = client.put(
        f"/api/v1/companies/{company.id}/ai/automation",
        headers=company.headers,
        json={
            "draft_from_attachment": False,
            "categorize_statements": False,
            "weekly_review": True,
            "expected_revision": 0,
        },
    )
    assert response.status_code == 200, response.text
    ledger = Ledger(client, company)
    ledger.posted([("571", 1_475_000, 0), ("701", 0, 1_475_000)], journal="CA")
    ledger.posted([("601", 400_000, 0), ("571", 0, 400_000)], journal="CA")
    ledger.posted([("601", 2_000_000, 0), ("521", 0, 2_000_000)], journal="BQ")
    created = ledger.create([("601", 10_000, 0), ("571", 0, 10_000)], journal="CA")
    assert created.status_code == 201, created.text  # brouillon laissé non validé
    return company


@pytest.fixture
def lundi(client: TestClient, dossier: CompanyFixture) -> Iterator[date]:
    with time_machine.travel(LUNDI, tick=True):
        dossier.headers = dossier.owner.headers(client)
        yield LUNDI
    dossier.headers = dossier.owner.headers(client)


def _executer(db: Session, company: CompanyFixture, day: date) -> AiAgentRun:
    bind_tenant(db, company.id)
    db.expire_all()
    run = db.execute(
        select(AiAgentRun).where(AiAgentRun.subject_key == finance_report.subject(day))
    ).scalar_one()
    executor.execute(db, company.id, run.id, "w-a07")
    bind_tenant(db, company.id)
    db.expire_all()
    return db.get_one(AiAgentRun, run.id)


def test_rapport_reprend_les_chiffres_de_kora_avec_leurs_sources(
    db: Session, dossier: CompanyFixture, lundi: date
) -> None:
    bind_tenant(db, dossier.id)
    report = finance_report.build(db, dossier.id, lundi)
    board = dashboard.compute(db, dossier.id, lundi)
    sales = receivables_kpis(db, dossier.id, lundi)
    assert report["treasury"]["total"] == str(board.treasury_total) == "-925000"
    assert report["treasury"]["source"] == "tresorerie"
    assert report["activity"]["revenue_ytd"] == str(board.year_to_date.revenue) == "1475000"
    assert report["activity"]["result_ytd"] == str(board.year_to_date.result)
    assert report["receivables"]["dso_days"] == sales.dso_days
    assert report["margin_wcr"]["available"] is True
    assert report["margin_wcr"]["source"] == "etats-financiers"
    assert report["forecast"]["available"] is True
    assert set(report["forecast"]["balances"]) == {"30", "60", "90"}
    assert report["forecast"]["prudent"]["status"] in {"SAIN", "SOUS_SURVEILLANCE", "CRITIQUE"}
    codes = {a["code"] for a in report["anomalies"]}
    assert "brouillons_non_valides" in codes
    negatives = [a["account"] for a in report["anomalies"] if a["code"] == "tresorerie_negative"]
    assert negatives
    assert all(n.startswith("52") for n in negatives)
    assert report["variations"] == {"since": None, "items": {}}


def test_lundi_une_execution_par_semaine_sans_modele_ni_effet(
    db: Session, client: TestClient, dossier: CompanyFixture, lundi: date
) -> None:
    bind_tenant(db, dossier.id)
    assert not finance_report.submit_weekly(db, dossier.id, lundi + timedelta(days=1))
    bind_tenant(db, dossier.id)
    assert finance_report.submit_weekly(db, dossier.id, lundi)
    bind_tenant(db, dossier.id)
    assert not finance_report.submit_weekly(db, dossier.id, lundi)  # même semaine
    run = _executer(db, dossier, lundi)
    assert run.status == RunStatus.WAITING_REVIEW
    assert (run.steps_used, run.calls_used, run.max_calls) == (2, 0, 0)
    bind_tenant(db, dossier.id)
    proposal = db.execute(select(AiAgentProposal)).scalar_one()
    assert proposal.kind == finance_report.KIND
    assert proposal.required_permission == "entries:read"
    seen = client.post(
        f"/api/v1/companies/{dossier.id}/ai/agent-proposals/{proposal.id}/approve",
        headers=dossier.headers,
    )
    assert seen.status_code == 200, seen.text
    assert seen.json()["proposal"]["status"] == "APPROVED"
    assert _executer(db, dossier, lundi).status == RunStatus.SUCCEEDED


def test_variations_et_rapport_precedent_perime(
    db: Session, client: TestClient, dossier: CompanyFixture, lundi: date
) -> None:
    bind_tenant(db, dossier.id)
    assert finance_report.submit_weekly(db, dossier.id, lundi)
    _executer(db, dossier, lundi)
    bind_tenant(db, dossier.id)
    first = db.execute(select(AiAgentProposal)).scalar_one()
    Ledger(client, dossier).posted([("571", 500_000, 0), ("701", 0, 500_000)], journal="CA")
    suivant = lundi + timedelta(days=7)
    with time_machine.travel(suivant, tick=True):
        dossier.headers = dossier.owner.headers(client)
        bind_tenant(db, dossier.id)
        assert finance_report.submit_weekly(db, dossier.id, suivant)
        _executer(db, dossier, suivant)
        bind_tenant(db, dossier.id)
        second = db.execute(
            select(AiAgentProposal).where(AiAgentProposal.id != first.id)
        ).scalar_one()
        variations = second.payload["variations"]
        assert variations["since"] == lundi.isoformat()
        assert variations["items"]["tresorerie"]["delta"] == "500000"
        old = client.post(
            f"/api/v1/companies/{dossier.id}/ai/agent-proposals/{first.id}/approve",
            headers=dossier.headers,
        )
        assert old.status_code == 200, old.text
        assert old.json()["proposal"]["status"] == "STALE"
    dossier.headers = dossier.owner.headers(client)


def test_orchestrateur_coupe_ou_revue_non_choisie(
    db: Session,
    make_company: MakeCompany,
    dossier: CompanyFixture,
    module_ia: SetModule,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    other = make_company()
    module_ia(other, True)
    bind_tenant(db, other.id)
    assert not finance_report.submit_weekly(db, other.id, LUNDI)
    monkeypatch.setattr(get_settings(), "ai_agents_enabled", False)
    bind_tenant(db, dossier.id)
    assert not finance_report.submit_weekly(db, dossier.id, LUNDI)
    bind_tenant(db, dossier.id)
    assert db.execute(select(AiAgentRun)).scalars().all() == []


def test_passage_du_worker_le_lundi(db: Session, dossier: CompanyFixture, lundi: date) -> None:
    from kora.worker.tasks import run_ai_automations  # noqa: PLC0415

    run_ai_automations.fn(str(dossier.id))
    run_ai_automations.fn(str(dossier.id))
    bind_tenant(db, dossier.id)
    db.expire_all()
    found = (
        db.execute(select(AiAgentRun).where(AiAgentRun.agent == finance_report.AGENT))
        .scalars()
        .all()
    )
    assert [r.subject_key for r in found] == [finance_report.subject(utcnow().date())]
