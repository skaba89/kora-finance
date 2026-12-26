"""A06 — agent de recouvrement : liste quotidienne et priorisée des relances à faire.

Recette :
- classement déterministe : tranche de retard, puis solde restant, puis ancienneté ;
  montants en chaînes ; signalements « sans email », « relancée aujourd'hui » ;
- exécution quotidienne (orchestrateur actif + choix « messages de relance » du
  dossier) : une seule par jour, tâche interne déposée, aucun appel de modèle ;
- prise en charge (`sales:manage`) sans aucun effet : aucune relance créée ni envoyée ;
  le lecteur ne peut pas la prendre en charge ;
- péremption : une relance faite entre-temps rend la tâche périmée ;
- sans facture échue : aucune tâche ; orchestrateur coupé : aucune exécution.

L'horloge est déplacée (factures émises à échéance future, règle 4B) comme dans les
tests des relances.
"""

from collections.abc import Callable
from datetime import timedelta

import pytest
import time_machine
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from kora.ai.agents import collections, executor
from kora.core.config import get_settings
from kora.db.tenant import bind_tenant
from kora.models.agents import AiAgentProposal, AiAgentRun, RunStatus
from kora.models.common import utcnow
from kora.models.sales import SalesReminder
from tests.conftest import CompanyFixture, UserFixture
from tests.test_a03b_outils import _member
from tests.test_ai_automatismes import module_ia  # noqa: F401  (fixture)
from tests.test_sales import Sales, _dossier
from tests.test_sales_reminders import Reminders, _facture_echue, _relance, _tier_avec_email

MakeCompany = Callable[..., CompanyFixture]
MakeUser = Callable[..., UserFixture]
SetModule = Callable[[CompanyFixture, bool], None]
PLUS_TARD = 45  # jours : les factures à échéance J+10 / J+12 sont échues de 35 / 33 jours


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
    company = _dossier(make_company)
    module_ia(company, True)
    response = client.put(
        f"/api/v1/companies/{company.id}/ai/automation",
        headers=company.headers,
        json={
            "draft_from_attachment": False,
            "categorize_statements": False,
            "reminder_drafts": True,
            "expected_revision": 0,
        },
    )
    assert response.status_code == 200, response.text
    return company


def _factures(client: TestClient, company: CompanyFixture) -> dict[str, str]:
    sales = Sales(client, company)
    return {
        "petite": _facture_echue(sales, client, company, total=200_000),
        "grosse": _facture_echue(sales, client, company, total=9_000_000),
        "recente": _facture_echue(sales, client, company, jours_echeance=40, total=50_000_000),
        "sans_email": _facture_echue(
            sales,
            client,
            company,
            partner_id=_tier_avec_email(client, company, email=None),
            jours_echeance=12,
            total=100_000,
        ),
    }


def _plus_tard(client: TestClient, company: CompanyFixture) -> time_machine.travel:
    return time_machine.travel(utcnow() + timedelta(days=PLUS_TARD))


def _executer(db: Session, company: CompanyFixture) -> AiAgentRun:
    bind_tenant(db, company.id)
    db.expire_all()
    run = db.execute(
        select(AiAgentRun).where(AiAgentRun.subject_key == collections.subject(utcnow().date()))
    ).scalar_one()
    executor.execute(db, company.id, run.id, "w-a06")
    bind_tenant(db, company.id)
    db.expire_all()
    return db.get_one(AiAgentRun, run.id)


def _relances(db: Session, company: CompanyFixture) -> int:
    bind_tenant(db, company.id)
    return db.execute(select(func.count()).select_from(SalesReminder)).scalar_one()


def test_liste_priorisee_par_tranche_puis_solde(
    db: Session, client: TestClient, dossier: CompanyFixture
) -> None:
    ids = _factures(client, dossier)
    with _plus_tard(client, dossier):
        bind_tenant(db, dossier.id)
        result = collections.worklist(db, dossier.id, utcnow().date())
    # 35 et 33 jours : tranche 31–60, la plus grosse d'abord ; la récente (5 jours de
    # retard) vient après malgré son montant : la tranche de retard prime.
    order = [item["document_id"] for item in result.items]
    assert order == [ids["grosse"], ids["petite"], ids["sans_email"], ids["recente"]]
    first = result.items[0]
    assert first["outstanding_ttc"] == "9000000"
    assert first["bucket"] == "31_60"
    assert first["next_level"] == 1
    assert "retard de 35 jour(s)" in first["reasons"]
    by_id = {item["document_id"]: item for item in result.items}
    assert by_id[ids["sans_email"]]["flags"] == ["sans_email"]
    assert result.by_bucket == {"plus_de_90": 0, "61_90": 0, "31_60": 3, "1_30": 1}
    assert result.total_outstanding == 200_000 + 9_000_000 + 50_000_000 + 100_000
    assert result.truncated is False


def test_execution_quotidienne_unique_tache_sans_effet(
    db: Session, client: TestClient, dossier: CompanyFixture, make_user: MakeUser
) -> None:
    _factures(client, dossier)
    reader = _member(db, make_user, dossier, "PME_LECTEUR")
    with _plus_tard(client, dossier):
        dossier.headers = dossier.owner.headers(client)
        reader_headers = UserFixture(reader.id, reader.email, "Mot-de-passe-solide-2026").headers(
            client
        )
        today = utcnow().date()
        bind_tenant(db, dossier.id)
        assert collections.submit_daily(db, dossier.id, today)
        bind_tenant(db, dossier.id)
        assert not collections.submit_daily(db, dossier.id, today)  # une seule par jour
        run = _executer(db, dossier)
        assert run.status == RunStatus.WAITING_REVIEW
        assert (run.steps_used, run.calls_used, run.max_calls) == (2, 0, 0)
        bind_tenant(db, dossier.id)
        proposal = db.execute(select(AiAgentProposal)).scalar_one()
        assert proposal.kind == collections.KIND
        assert proposal.required_permission == "sales:manage"
        assert proposal.payload["total_count"] == 4
        url = f"/api/v1/companies/{dossier.id}/ai/agent-proposals/{proposal.id}/approve"
        assert client.post(url, headers=reader_headers).status_code == 403
        taken = client.post(url, headers=dossier.headers)
        assert taken.status_code == 200, taken.text
        assert taken.json()["proposal"]["status"] == "APPROVED"
        # Prise en charge sans effet : aucune relance créée, rien d'envoyé.
        assert _relances(db, dossier) == 0
        assert _executer(db, dossier).status == RunStatus.SUCCEEDED
    dossier.headers = dossier.owner.headers(client)


def test_relance_faite_entre_temps_rend_la_tache_perimee(
    db: Session, client: TestClient, dossier: CompanyFixture
) -> None:
    ids = _factures(client, dossier)
    with _plus_tard(client, dossier):
        dossier.headers = dossier.owner.headers(client)
        today = utcnow().date()
        bind_tenant(db, dossier.id)
        assert collections.submit_daily(db, dossier.id, today)
        _executer(db, dossier)
        bind_tenant(db, dossier.id)
        proposal = db.execute(select(AiAgentProposal)).scalar_one()
        made = _relance(Reminders(client, dossier), ids["grosse"], today.isoformat())
        assert made.status_code == 201, made.text
        response = client.post(
            f"/api/v1/companies/{dossier.id}/ai/agent-proposals/{proposal.id}/approve",
            headers=dossier.headers,
        )
        assert response.status_code == 200, response.text
        assert response.json()["proposal"]["status"] == "STALE"
    dossier.headers = dossier.owner.headers(client)


def test_sans_facture_echue_aucune_tache(db: Session, dossier: CompanyFixture) -> None:
    today = utcnow().date()
    bind_tenant(db, dossier.id)
    assert collections.submit_daily(db, dossier.id, today)
    assert _executer(db, dossier).status == RunStatus.SUCCEEDED
    bind_tenant(db, dossier.id)
    assert db.execute(select(AiAgentProposal)).scalars().all() == []


def test_orchestrateur_coupe_ou_choix_absent(
    db: Session,
    dossier: CompanyFixture,
    make_company: MakeCompany,
    module_ia: SetModule,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    other = _dossier(make_company)
    module_ia(other, True)  # module actif, mais messages de relance non choisis
    bind_tenant(db, other.id)
    assert not collections.submit_daily(db, other.id, utcnow().date())
    monkeypatch.setattr(get_settings(), "ai_agents_enabled", False)
    bind_tenant(db, dossier.id)
    assert not collections.submit_daily(db, dossier.id, utcnow().date())
    bind_tenant(db, dossier.id)
    assert db.execute(select(AiAgentRun)).scalars().all() == []


def test_passage_quotidien_du_worker_cree_la_liste_du_jour(
    db: Session, client: TestClient, dossier: CompanyFixture
) -> None:
    from kora.worker.tasks import run_ai_automations  # noqa: PLC0415

    _factures(client, dossier)
    with _plus_tard(client, dossier):
        run_ai_automations.fn(str(dossier.id))
        run_ai_automations.fn(str(dossier.id))  # second passage du jour : sans effet
        bind_tenant(db, dossier.id)
        db.expire_all()
        found = db.execute(select(AiAgentRun)).scalars().all()
        assert [r.subject_key for r in found] == [collections.subject(utcnow().date())]
        assert found[0].status == RunStatus.QUEUED
