"""A10b — pause d'un agent pour un dossier.

Recette :
- la liste des agents montre chaque agent inscrit et sa pause pour le dossier ;
- pause : aucune exécution créée par `executor.submit`, l'exécution déjà en file est
  annulée (`agent_paused`) au lieu d'être lancée ; reprise : l'agent repart ;
- pause et reprise idempotentes, auditées une seule fois ; agent inconnu : 404 ;
- droit exigé : celui de l'annulation (lecteur refusé) ; la pause d'un dossier ne touche
  pas un autre dossier.
"""

from collections.abc import Callable
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.ai.agents import executor, runs
from kora.core.config import get_settings
from kora.db.tenant import bind_tenant
from kora.models.agents import AiAgentRun, AiAgentRunEvent, RunStatus
from kora.models.audit import AuditEvent
from kora.models.common import utcnow
from tests.conftest import CompanyFixture, UserFixture
from tests.test_a03b_outils import AGENT, _member, actif, catalogue  # noqa: F401
from tests.test_ai_automatismes import module_ia  # noqa: F401  (fixture)

MakeUser = Callable[..., UserFixture]
MakeCompany = Callable[..., CompanyFixture]
SetModule = Callable[[CompanyFixture, bool], None]


@pytest.fixture(autouse=True)
def inscrit(catalogue: None) -> None:  # noqa: F811
    """Le registre d'essai (vidé par `catalogue`) contient l'agent « essai »."""
    executor._REGISTRY[AGENT] = lambda _context: "succeeded"


def _url(company: CompanyFixture, suffix: str = "") -> str:
    return f"/api/v1/companies/{company.id}/ai/agents{suffix}"


def _spec(key: str) -> runs.RunSpec:
    return runs.RunSpec(
        agent=AGENT[0],
        version=AGENT[1],
        subject_key=key,
        policy_version="2026-12-26",
        model_digest=None,
        snapshot={},
    )


def _state(client: TestClient, company: CompanyFixture) -> dict[str, object]:
    rows: list[dict[str, object]] = client.get(_url(company), headers=company.headers).json()
    return next(row for row in rows if row["agent"] == AGENT[0])


def test_pause_bloque_creation_et_annule_la_file(
    actif: CompanyFixture,  # noqa: F811
    db: Session,
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(get_settings(), "ai_agents_enabled", True)
    assert _state(client, actif)["paused"] is False
    bind_tenant(db, actif.id)
    queued, _ = runs.create(db, actif.id, _spec("avant"), utcnow(), timedelta(hours=1))
    db.commit()

    response = client.post(_url(actif, f"/{AGENT[0]}/pause"), headers=actif.headers)
    assert response.status_code == 200, response.text
    assert response.json()["paused"] is True
    assert response.json()["paused_by_user_id"] == str(actif.owner.id)

    bind_tenant(db, actif.id)
    assert executor.submit(db, actif.id, _spec("pendant")) is None
    assert executor.execute(db, actif.id, queued.id, "w") is None
    bind_tenant(db, actif.id)
    db.expire_all()
    run = db.get_one(AiAgentRun, queued.id)
    assert run.status == RunStatus.CANCELLED
    detail = db.scalar(
        select(AiAgentRunEvent.detail).where(
            AiAgentRunEvent.run_id == queued.id, AiAgentRunEvent.kind == "cancelled"
        )
    )
    assert detail == {"reason": "agent_paused"}
    assert db.scalar(select(AiAgentRun).where(AiAgentRun.subject_key == "pendant")) is None

    resumed = client.post(_url(actif, f"/{AGENT[0]}/resume"), headers=actif.headers)
    assert resumed.status_code == 200, resumed.text
    assert resumed.json() == {
        "agent": AGENT[0],
        "paused": False,
        "paused_at": None,
        "paused_by_user_id": None,
    }
    bind_tenant(db, actif.id)
    created = executor.submit(db, actif.id, _spec("apres"))
    assert created is not None
    assert created[1] is True
    db.commit()


def test_idempotence_audit_et_agent_inconnu(
    actif: CompanyFixture,  # noqa: F811
    db: Session,
    client: TestClient,
) -> None:
    for _ in range(2):
        assert client.post(_url(actif, f"/{AGENT[0]}/pause"), headers=actif.headers).is_success
    for _ in range(2):
        assert client.post(_url(actif, f"/{AGENT[0]}/resume"), headers=actif.headers).is_success
    bind_tenant(db, actif.id)
    actions = db.scalars(
        select(AuditEvent.action)
        .where(AuditEvent.entity_type == "ai_agent")
        .order_by(AuditEvent.seq)
    ).all()
    assert actions == ["ai_agent.paused", "ai_agent.resumed"]
    unknown = client.post(_url(actif, "/inconnu.agent/pause"), headers=actif.headers)
    assert unknown.status_code == 404
    invalid = client.post(_url(actif, "/Pas un nom/pause"), headers=actif.headers)
    assert invalid.status_code == 422


def test_droit_et_isolation_entre_dossiers(
    actif: CompanyFixture,  # noqa: F811
    db: Session,
    client: TestClient,
    *,
    make_company: MakeCompany,
    module_ia: SetModule,  # noqa: F811
    make_user: MakeUser,
) -> None:
    person = _member(db, make_user, actif, "PME_LECTEUR")
    reader = UserFixture(person.id, person.email, "Mot-de-passe-solide-2026").headers(client)
    refused = client.post(_url(actif, f"/{AGENT[0]}/pause"), headers=reader)
    assert refused.status_code == 403
    assert client.get(_url(actif), headers=reader).status_code == 200

    other = make_company()
    module_ia(other, True)
    assert client.post(_url(actif, f"/{AGENT[0]}/pause"), headers=actif.headers).is_success
    assert _state(client, actif)["paused"] is True
    assert _state(client, other)["paused"] is False
