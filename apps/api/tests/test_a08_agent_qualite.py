"""A08 — agent qualité des données et audit : contrôle hebdomadaire.

Recette :
- constats L5a de l'exercice repris tels quels (gravité, nombre, références) ;
- chaîne d'audit vérifiée (intègre ici) ; une chaîne rompue compte « important » ;
- données manquantes : client sans email, tiers sans identifiant fiscal ;
- lignes de relevé à rapprocher comptées ;
- le lundi seulement, une exécution par semaine, aucun appel de modèle, prise de
  connaissance sans effet ; orchestrateur coupé ou revue non choisie : rien.
"""

from collections.abc import Callable, Iterator
from datetime import date, timedelta

import pytest
import time_machine
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.ai.agents import data_quality, executor
from kora.audit.service import ChainVerification
from kora.core.config import get_settings
from kora.db.tenant import bind_tenant
from kora.models.agents import AiAgentProposal, AiAgentRun, RunStatus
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


def _choisir_revue(client: TestClient, company: CompanyFixture) -> None:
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


@pytest.fixture
def dossier(
    client: TestClient,
    make_company: MakeCompany,
    module_ia: SetModule,  # noqa: F811
) -> CompanyFixture:
    company = make_company()
    module_ia(company, True)
    _choisir_revue(client, company)
    ledger = Ledger(client, company)
    ledger.posted([("571", 1_475_000, 0), ("701", 0, 1_475_000)], journal="CA")
    old = ledger.create(
        [("601", 10_000, 0), ("571", 0, 10_000)], journal="CA", entry_date="2026-03-02"
    )
    assert old.status_code == 201, old.text  # brouillon ancien jamais validé
    partner = client.post(
        f"/api/v1/companies/{company.id}/partners",
        headers=company.headers,
        json={"name": "Client Sans Coordonnées", "is_client": True},
    )
    assert partner.status_code == 201, partner.text
    complete = client.post(
        f"/api/v1/companies/{company.id}/partners",
        headers=company.headers,
        json={
            "name": "Client Complet",
            "is_client": True,
            "email": "compta@client-complet.gn",
            "tax_id": "NIU0000000001",
        },
    )
    assert complete.status_code == 201, complete.text  # ne doit apparaître nulle part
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
        select(AiAgentRun).where(AiAgentRun.subject_key == data_quality.subject(day))
    ).scalar_one()
    executor.execute(db, company.id, run.id, "w-a08")
    bind_tenant(db, company.id)
    db.expire_all()
    return db.get_one(AiAgentRun, run.id)


def test_controle_reprend_l5a_audit_et_donnees_manquantes(
    db: Session, dossier: CompanyFixture, lundi: date
) -> None:
    bind_tenant(db, dossier.id)
    report = data_quality.build(db, dossier.id, lundi)
    rules = {item["rule"]: item for item in report["review"]}
    assert rules["old_drafts"]["count"] == 1
    assert rules["old_drafts"]["severity"] == "info"
    assert rules["old_drafts"]["source"] == "revue"
    assert report["audit_chain"]["ok"] is True
    assert report["audit_chain"]["events_checked"] > 0
    missing = {item["code"]: item for item in report["missing_data"]}
    assert missing["client_sans_email"]["count"] == 1
    assert missing["client_sans_email"]["partners"][0]["name"] == "Client Sans Coordonnées"
    assert missing["tiers_sans_identifiant_fiscal"]["count"] == 1
    assert report["reconciliation"] == {
        "pending_lines": 0,
        "oldest_value_date": None,
        "source": "tresorerie",
    }
    assert report["summary"]["important"] == 0
    assert report["period"] == {"date_from": "2026-01-01", "date_to": "2026-12-28"}


def test_chaine_audit_rompue_comptee_importante(
    db: Session, dossier: CompanyFixture, lundi: date, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        data_quality,
        "verify_chain",
        lambda _session: ChainVerification(False, 3, 4, "contenu altéré"),
    )
    bind_tenant(db, dossier.id)
    report = data_quality.build(db, dossier.id, lundi)
    assert report["audit_chain"]["ok"] is False
    assert report["audit_chain"]["broken_at_seq"] == 4
    assert report["audit_chain"]["severity"] == "important"
    assert report["summary"]["important"] == 1


def test_lundi_une_execution_par_semaine_sans_modele_ni_effet(
    db: Session, client: TestClient, dossier: CompanyFixture, lundi: date
) -> None:
    bind_tenant(db, dossier.id)
    assert not data_quality.submit_weekly(db, dossier.id, lundi + timedelta(days=2))
    bind_tenant(db, dossier.id)
    assert data_quality.submit_weekly(db, dossier.id, lundi)
    bind_tenant(db, dossier.id)
    assert not data_quality.submit_weekly(db, dossier.id, lundi)
    run = _executer(db, dossier, lundi)
    assert run.status == RunStatus.WAITING_REVIEW
    assert (run.steps_used, run.calls_used, run.max_calls) == (2, 0, 0)
    bind_tenant(db, dossier.id)
    proposal = db.execute(select(AiAgentProposal)).scalar_one()
    assert proposal.kind == data_quality.KIND
    seen = client.post(
        f"/api/v1/companies/{dossier.id}/ai/agent-proposals/{proposal.id}/approve",
        headers=dossier.headers,
    )
    assert seen.status_code == 200, seen.text
    assert seen.json()["proposal"]["status"] == "APPROVED"
    assert _executer(db, dossier, lundi).status == RunStatus.SUCCEEDED
    # Sans effet : le brouillon ancien et le tiers incomplet sont inchangés.
    bind_tenant(db, dossier.id)
    assert data_quality.build(db, dossier.id, lundi)["missing_data"]


def test_controle_plus_recent_rend_le_precedent_perime(
    db: Session, client: TestClient, dossier: CompanyFixture, lundi: date
) -> None:
    bind_tenant(db, dossier.id)
    assert data_quality.submit_weekly(db, dossier.id, lundi)
    _executer(db, dossier, lundi)
    bind_tenant(db, dossier.id)
    first = db.execute(select(AiAgentProposal)).scalar_one()
    suivant = lundi + timedelta(days=7)
    with time_machine.travel(suivant, tick=True):
        dossier.headers = dossier.owner.headers(client)
        bind_tenant(db, dossier.id)
        assert data_quality.submit_weekly(db, dossier.id, suivant)
        _executer(db, dossier, suivant)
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
    assert not data_quality.submit_weekly(db, other.id, LUNDI)
    monkeypatch.setattr(get_settings(), "ai_agents_enabled", False)
    bind_tenant(db, dossier.id)
    assert not data_quality.submit_weekly(db, dossier.id, LUNDI)
    bind_tenant(db, dossier.id)
    assert db.execute(select(AiAgentRun)).scalars().all() == []
