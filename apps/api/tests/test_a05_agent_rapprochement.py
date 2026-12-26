"""A05 — agent de rapprochement d'un relevé importé (règles 3C, sans modèle).

Recette :
- import d'un relevé (orchestrateur actif + déclenchement « relevés » du dossier) :
  une exécution ; paires nettes proposées avec score et raisons, cas ambigus et sans
  candidat listés sans être proposés ; aucun appel de modèle ; rien de rapproché ;
- approbation (`treasury:manage`) : chaque paire confirmée par le rapprochement 3C, au
  nom de la personne qui approuve, audit par ligne ; le lecteur ne peut pas approuver ;
- péremption : une ligne rapprochée à la main entre-temps rend la proposition périmée,
  rien n'est appliqué ;
- dédoublonnage : un mouvement visé par deux lignes n'est proposé pour aucune ;
- orchestrateur coupé : aucune exécution.

Les relevés sont insérés directement (le fichier importé, stocké en S3, n'est pas
l'objet de ces tests) ; les mouvements passent par l'API, comme en vrai.
"""

import hashlib
import uuid
from collections.abc import Callable
from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.ai import automation
from kora.ai.agents import executor, reconciliation
from kora.core.config import get_settings
from kora.db.tenant import bind_tenant
from kora.models.agents import AiAgentProposal, AiAgentRun, RunStatus
from kora.models.audit import AuditEvent
from kora.models.treasury import BankStatement, BankStatementLine
from tests.conftest import CompanyFixture, UserFixture
from tests.test_a03b_outils import _member
from tests.test_ai_automatismes import module_ia  # noqa: F401  (fixture)
from tests.test_treasury import _movement_body
from tests.test_treasury_statements import _banque_id

MakeCompany = Callable[..., CompanyFixture]
MakeUser = Callable[..., UserFixture]
SetModule = Callable[[CompanyFixture, bool], None]
Line = tuple[str, int, str]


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
            "categorize_statements": True,
            "expected_revision": 0,
        },
    )
    assert response.status_code == 200, response.text
    return company


def _mouvement(
    client: TestClient,
    company: CompanyFixture,
    account_id: str,
    *,
    day: str,
    amount: str,
    label: str,
) -> str:
    response = client.post(
        f"/api/v1/companies/{company.id}/treasury/accounts/{account_id}/movements",
        headers=company.headers,
        json=_movement_body(client, company, amount=amount, movement_date=day, label=label),
    )
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def _releve(db: Session, company: CompanyFixture, account_id: str, lines: list[Line]) -> uuid.UUID:
    bind_tenant(db, company.id)
    days = [date.fromisoformat(day) for day, _, _ in lines]
    statement = BankStatement(
        tenant_id=company.id,
        financial_account_id=uuid.UUID(account_id),
        filename="releve-mars.ofx",
        format="OFX",
        size_bytes=1000,
        sha256=hashlib.sha256(uuid.uuid4().bytes).hexdigest(),
        line_count=len(lines),
        period_start=min(days),
        period_end=max(days),
        storage_key=f"essai/{uuid.uuid4()}",
        wrapped_key=b"cle-enveloppee-factice",
        uploaded_by_user_id=company.owner.id,
    )
    db.add(statement)
    db.flush()
    for number, (day, amount, label) in enumerate(lines, start=1):
        db.add(
            BankStatementLine(
                tenant_id=company.id,
                statement_id=statement.id,
                line_no=number,
                value_date=date.fromisoformat(day),
                amount=amount,
                label=label,
                content_hash=hashlib.sha256(uuid.uuid4().bytes).hexdigest(),
            )
        )
    db.commit()
    return statement.id


def _importer(db: Session, company: CompanyFixture, statement_id: uuid.UUID) -> bool:
    bind_tenant(db, company.id)
    return automation.after_statement_imported(
        db,
        company_id=company.id,
        user_id=company.owner.id,
        ip_address=None,
        statement_id=statement_id,
    )


def _executer(db: Session, company: CompanyFixture, statement_id: uuid.UUID) -> AiAgentRun:
    bind_tenant(db, company.id)
    db.expire_all()
    run = db.execute(
        select(AiAgentRun).where(AiAgentRun.subject_key == reconciliation.subject(statement_id))
    ).scalar_one()
    executor.execute(db, company.id, run.id, "w-a05")
    bind_tenant(db, company.id)
    db.expire_all()
    return db.get_one(AiAgentRun, run.id)


def _proposition(db: Session, company: CompanyFixture) -> AiAgentProposal:
    bind_tenant(db, company.id)
    db.expire_all()
    return db.execute(select(AiAgentProposal)).scalar_one()


def _statuts(db: Session, company: CompanyFixture, statement_id: uuid.UUID) -> dict[int, str]:
    bind_tenant(db, company.id)
    db.expire_all()
    rows = db.execute(
        select(BankStatementLine.line_no, BankStatementLine.status).where(
            BankStatementLine.statement_id == statement_id
        )
    ).all()
    return {number: status for number, status in rows}


def _scenario(
    db: Session, client: TestClient, company: CompanyFixture
) -> tuple[uuid.UUID, dict[str, Any]]:
    """Ligne 1 : paire nette ; ligne 2 : deux mouvements identiques (ambiguë) ;
    ligne 3 : aucun mouvement comparable."""
    account_id = _banque_id(client, company)
    net = _mouvement(
        client, company, account_id, day="2026-03-02", amount="1500000", label="Dépôt client Diallo"
    )
    _mouvement(client, company, account_id, day="2026-03-05", amount="750000", label="Dépôt caisse")
    _mouvement(
        client, company, account_id, day="2026-03-05", amount="750000", label="Dépôt guichet"
    )
    statement_id = _releve(
        db,
        company,
        account_id,
        [
            ("2026-03-02", 1_500_000, "VERSEMENT DIALLO"),
            ("2026-03-05", 750_000, "DEPOT ESPECES"),
            ("2026-03-07", 99_000, "REMISE CHEQUE"),
        ],
    )
    return statement_id, {"net": net, "account_id": account_id}


def test_import_prepare_les_paires_nettes_sans_rien_rapprocher(
    db: Session, client: TestClient, dossier: CompanyFixture
) -> None:
    statement_id, ids = _scenario(db, client, dossier)
    assert _importer(db, dossier, statement_id)
    run = _executer(db, dossier, statement_id)
    assert run.status == RunStatus.WAITING_REVIEW
    assert (run.steps_used, run.calls_used, run.max_calls) == (2, 0, 0)  # aucun appel de modèle
    proposal = _proposition(db, dossier)
    assert proposal.kind == reconciliation.KIND
    assert proposal.required_permission == "treasury:manage"
    assert proposal.target_id == statement_id
    payload = proposal.payload
    assert [p["line_no"] for p in payload["pairs"]] == [1]
    pair = payload["pairs"][0]
    assert pair["movement_id"] == ids["net"]
    assert pair["amount"] == "1500000"  # montant en chaîne, jamais de flottant
    assert "même date" in pair["reasons"]
    assert [a["line_no"] for a in payload["ambiguous"]] == [2]
    assert payload["ambiguous"][0]["candidates"] == 2
    assert [u["line_no"] for u in payload["unmatched"]] == [3]
    assert payload["truncated"] is False
    # Rien n'est rapproché par l'agent.
    assert set(_statuts(db, dossier, statement_id).values()) == {"PENDING"}


def test_approbation_confirme_par_le_rapprochement_3c(
    db: Session, client: TestClient, dossier: CompanyFixture, make_user: MakeUser
) -> None:
    statement_id, _ = _scenario(db, client, dossier)
    assert _importer(db, dossier, statement_id)
    _executer(db, dossier, statement_id)
    proposal = _proposition(db, dossier)
    url = f"/api/v1/companies/{dossier.id}/ai/agent-proposals/{proposal.id}/approve"

    reader = _member(db, make_user, dossier, "PME_LECTEUR")
    reader_headers = UserFixture(reader.id, reader.email, "Mot-de-passe-solide-2026").headers(
        client
    )
    assert client.post(url, headers=reader_headers).status_code == 403
    assert set(_statuts(db, dossier, statement_id).values()) == {"PENDING"}

    approved = client.post(url, headers=dossier.headers)
    assert approved.status_code == 200, approved.text
    assert approved.json()["proposal"]["status"] == "APPROVED"
    assert _statuts(db, dossier, statement_id) == {1: "MATCHED", 2: "PENDING", 3: "PENDING"}
    bind_tenant(db, dossier.id)
    actions = db.execute(
        select(AuditEvent.action, AuditEvent.actor_user_id).where(
            AuditEvent.tenant_id == dossier.id
        )
    ).all()
    matched = [actor for action, actor in actions if "match" in action]
    assert matched == [dossier.owner.id]  # au nom de la personne qui approuve
    run = _executer(db, dossier, statement_id)
    assert run.status == RunStatus.SUCCEEDED


def test_ligne_rapprochee_a_la_main_rend_la_proposition_perimee(
    db: Session, client: TestClient, dossier: CompanyFixture
) -> None:
    statement_id, ids = _scenario(db, client, dossier)
    assert _importer(db, dossier, statement_id)
    _executer(db, dossier, statement_id)
    proposal = _proposition(db, dossier)
    line_id = proposal.payload["pairs"][0]["line_id"]
    manual = client.post(
        f"/api/v1/companies/{dossier.id}/treasury/statements/{statement_id}/lines/{line_id}/match",
        headers=dossier.headers,
        json={"movement_id": ids["net"]},
    )
    assert manual.status_code == 200, manual.text
    response = client.post(
        f"/api/v1/companies/{dossier.id}/ai/agent-proposals/{proposal.id}/approve",
        headers=dossier.headers,
    )
    assert response.status_code == 200, response.text
    assert response.json()["proposal"]["status"] == "STALE"


def test_mouvement_dispute_par_deux_lignes_non_propose(
    db: Session, client: TestClient, dossier: CompanyFixture
) -> None:
    account_id = _banque_id(client, dossier)
    _mouvement(client, dossier, account_id, day="2026-03-02", amount="500000", label="Dépôt unique")
    statement_id = _releve(
        db,
        dossier,
        account_id,
        [("2026-03-02", 500_000, "DEPOT A"), ("2026-03-02", 500_000, "DEPOT B")],
    )
    assert _importer(db, dossier, statement_id)
    run = _executer(db, dossier, statement_id)
    # Rien de net : l'exécution se termine sans proposition, l'écran 3C reste le chemin.
    assert run.status == RunStatus.SUCCEEDED
    bind_tenant(db, dossier.id)
    assert db.execute(select(AiAgentProposal)).scalars().all() == []


def test_orchestrateur_coupe_aucune_execution(
    db: Session, client: TestClient, dossier: CompanyFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "ai_agents_enabled", False)
    statement_id, _ = _scenario(db, client, dossier)
    _importer(db, dossier, statement_id)
    bind_tenant(db, dossier.id)
    assert db.execute(select(AiAgentRun)).scalars().all() == []
