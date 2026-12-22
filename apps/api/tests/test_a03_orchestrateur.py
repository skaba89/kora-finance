"""A03 — orchestrateur durable des agents IA.

Recette :
- une exécution par (dossier, agent, version, objet), même si la demande est doublée ;
- prise exclusive (verrou et bail), jamais deux workers en même temps ; reprise après
  expiration du bail, l'ancien titulaire perd la main ;
- réessais différés et bornés, lettre morte au-delà, échéance respectée ;
- budgets d'étapes et d'appels imposés avant consommation ;
- journal des transitions en ajout seul, exécutions jamais supprimées par l'application ;
- isolation entre dossiers (RLS) ;
- exécuteur : registre fermé, dossier revérifié à chaque prise, issue consignée ;
- coupe-circuit global désactivé par défaut.
"""

import dataclasses
import random
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.orm import Session

from kora.ai.agents import executor, runs
from kora.core.config import get_settings
from kora.db.session import get_sessionmaker
from kora.db.tenant import bind_tenant
from kora.models.agents import AiAgentRun, AiAgentRunEvent, RunStatus
from kora.models.common import utcnow
from kora.worker import tasks
from tests.conftest import CompanyFixture
from tests.test_ai_automatismes import module_ia  # noqa: F401  (fixture)

MakeCompany = Callable[..., CompanyFixture]
SetModule = Callable[[CompanyFixture, bool], None]
LEASE = timedelta(seconds=120)
DEADLINE = timedelta(hours=1)


BASE = runs.RunSpec(
    agent="essai",
    version=1,
    subject_key="attachment:1",
    policy_version="2026-12-21",
    model_digest="sha256:0123",
    snapshot={"attachment_id": "1"},
)


def _spec(**fields: Any) -> runs.RunSpec:
    return dataclasses.replace(BASE, **fields)


@pytest.fixture
def dossier(make_company: MakeCompany, db: Session) -> CompanyFixture:
    company = make_company()
    bind_tenant(db, company.id)
    return company


def _new(db: Session, company: CompanyFixture, now: datetime, **fields: Any) -> AiAgentRun:
    run, created = runs.create(db, company.id, _spec(**fields), now, DEADLINE)
    assert created
    db.commit()
    return run


def _events(db: Session, run: AiAgentRun) -> list[str]:
    return list(
        db.scalars(
            select(AiAgentRunEvent.kind)
            .where(AiAgentRunEvent.run_id == run.id)
            .order_by(AiAgentRunEvent.id)
        )
    )


def test_creation_idempotente(dossier: CompanyFixture, db: Session) -> None:
    now = utcnow()
    first, created = runs.create(db, dossier.id, _spec(), now, DEADLINE)
    second, created_again = runs.create(db, dossier.id, _spec(), now, DEADLINE)
    other_version, _ = runs.create(db, dossier.id, _spec(version=2), now, DEADLINE)
    db.commit()
    assert (created, created_again) == (True, False)
    assert first.id == second.id != other_version.id
    assert _events(db, first) == ["created"]
    assert first.status == RunStatus.QUEUED


def test_prise_exclusive_puis_reprise_apres_bail_expire(
    dossier: CompanyFixture, db: Session
) -> None:
    now = utcnow()
    run = _new(db, dossier, now)
    taken = runs.claim(db, dossier.id, run.id, worker="w1", now=now, lease=LEASE)
    db.commit()
    assert taken is not None
    assert (taken.status, taken.attempts, taken.lease_owner) == (RunStatus.RUNNING, 1, "w1")
    # Bail en cours : un second worker ne prend rien.
    assert runs.claim(db, dossier.id, run.id, worker="w2", now=now, lease=LEASE) is None

    later = now + LEASE + timedelta(seconds=1)
    resumed = runs.claim(db, dossier.id, run.id, worker="w2", now=later, lease=LEASE)
    db.commit()
    assert resumed is not None
    assert (resumed.lease_owner, resumed.attempts) == ("w2", 2)
    # L'ancien titulaire se réveille : il ne peut plus ni battre ni conclure.
    with pytest.raises(runs.LeaseLost):
        runs.heartbeat(db, dossier.id, run.id, worker="w1", now=later, lease=LEASE)
    with pytest.raises(runs.LeaseLost):
        runs.succeed(db, dossier.id, run.id, "w1", later, needs_review=False)
    db.rollback()
    bind_tenant(db, dossier.id)
    assert _events(db, run) == ["created", "claimed", "claimed"]


def test_deux_sessions_simultanees_une_seule_prise(dossier: CompanyFixture, db: Session) -> None:
    now = utcnow()
    run = _new(db, dossier, now)
    other = get_sessionmaker()()
    try:
        bind_tenant(other, dossier.id)
        first = runs.claim(db, dossier.id, run.id, worker="w1", now=now, lease=LEASE)
        # Ligne verrouillée par la première transaction, encore ouverte : sautée.
        second = runs.claim(other, dossier.id, run.id, worker="w2", now=now, lease=LEASE)
        assert first is not None
        assert second is None
        db.commit()
        other.rollback()
        bind_tenant(other, dossier.id)
        # Après validation : bail en cours, toujours rien à prendre.
        assert runs.claim(other, dossier.id, run.id, worker="w2", now=now, lease=LEASE) is None
    finally:
        other.rollback()
        other.close()


def test_reessai_differe_puis_lettre_morte(dossier: CompanyFixture, db: Session) -> None:
    now = utcnow()
    run = _new(db, dossier, now, max_attempts=2)
    assert runs.claim(db, dossier.id, run.id, worker="w", now=now, lease=LEASE) is not None
    runs.fail(
        db,
        dossier.id,
        run.id,
        "w",
        now,
        error_code="service_unavailable",
        retryable=True,
        backoff=timedelta(seconds=60),
    )
    db.commit()
    assert run.status == RunStatus.QUEUED
    assert run.not_before == now + timedelta(seconds=60)
    # Pas avant l'heure.
    assert runs.claim(db, dossier.id, run.id, worker="w", now=now, lease=LEASE) is None
    assert runs.due(db, dossier.id, now) == []
    retry_at = now + timedelta(seconds=61)
    assert runs.due(db, dossier.id, retry_at) == [run.id]
    assert runs.claim(db, dossier.id, run.id, worker="w", now=retry_at, lease=LEASE) is not None
    runs.fail(
        db,
        dossier.id,
        run.id,
        "w",
        retry_at,
        error_code="service_unavailable",
        retryable=True,
        backoff=timedelta(seconds=60),
    )
    db.commit()
    assert (run.status, run.attempts, run.last_error_code) == (
        RunStatus.FAILED,
        2,
        "service_unavailable",
    )
    assert run.finished_at is not None
    assert _events(db, run)[-1] == "dead_letter"


def test_erreur_definitive_sans_reessai(dossier: CompanyFixture, db: Session) -> None:
    now = utcnow()
    run = _new(db, dossier, now)
    runs.claim(db, dossier.id, run.id, worker="w", now=now, lease=LEASE)
    runs.fail(
        db,
        dossier.id,
        run.id,
        "w",
        now,
        error_code="invalid_input",
        retryable=False,
        backoff=timedelta(seconds=60),
    )
    db.commit()
    assert (run.status, run.attempts) == (RunStatus.FAILED, 1)
    assert _events(db, run)[-1] == "failed"


def test_bail_expire_au_dernier_essai_devient_lettre_morte(
    dossier: CompanyFixture, db: Session
) -> None:
    now = utcnow()
    run = _new(db, dossier, now, max_attempts=1)
    runs.claim(db, dossier.id, run.id, worker="w1", now=now, lease=LEASE)
    db.commit()
    later = now + LEASE + timedelta(seconds=1)
    assert runs.claim(db, dossier.id, run.id, worker="w2", now=later, lease=LEASE) is None
    db.commit()
    assert (run.status, run.last_error_code) == (RunStatus.FAILED, "attempts_exhausted")


def test_echeance_depassee(dossier: CompanyFixture, db: Session) -> None:
    now = utcnow()
    run = _new(db, dossier, now)
    late = now + DEADLINE
    assert runs.claim(db, dossier.id, run.id, worker="w", now=late, lease=LEASE) is None
    db.commit()
    assert (run.status, run.last_error_code) == (RunStatus.FAILED, "deadline_exceeded")
    # Un réessai qui tomberait après l'échéance n'est pas programmé.
    run2 = _new(db, dossier, now, subject_key="attachment:2")
    runs.claim(db, dossier.id, run2.id, worker="w", now=now, lease=LEASE)
    runs.fail(
        db,
        dossier.id,
        run2.id,
        "w",
        now,
        error_code="timeout",
        retryable=True,
        backoff=DEADLINE,
    )
    db.commit()
    assert run2.status == RunStatus.FAILED


def test_budgets_imposes_avant_consommation(dossier: CompanyFixture, db: Session) -> None:
    now = utcnow()
    run = _new(db, dossier, now, max_steps=3, max_calls=2)
    runs.claim(db, dossier.id, run.id, worker="w", now=now, lease=LEASE)
    for _ in range(2):
        runs.consume(db, dossier.id, run.id, "w", now, steps=1, calls=1)
    with pytest.raises(runs.BudgetExhausted):
        runs.consume(db, dossier.id, run.id, "w", now, steps=1, calls=1)
    runs.consume(db, dossier.id, run.id, "w", now, steps=1)
    with pytest.raises(runs.BudgetExhausted):
        runs.consume(db, dossier.id, run.id, "w", now, steps=1)
    db.commit()
    assert (run.steps_used, run.calls_used) == (3, 2)


def test_annulation_et_revue_humaine(dossier: CompanyFixture, db: Session) -> None:
    now = utcnow()
    run = _new(db, dossier, now)
    runs.claim(db, dossier.id, run.id, worker="w", now=now, lease=LEASE)
    runs.succeed(db, dossier.id, run.id, "w", now, needs_review=True)
    db.commit()
    assert (run.status, run.lease_owner, run.finished_at) == (RunStatus.WAITING_REVIEW, None, None)
    runs.review_done(db, dossier.id, run.id, dossier.owner.id, now)
    db.commit()
    assert run.status == RunStatus.SUCCEEDED

    other = _new(db, dossier, now, subject_key="attachment:3")
    runs.claim(db, dossier.id, other.id, worker="w", now=now, lease=LEASE)
    runs.cancel(db, dossier.id, other.id, actor="user:x", now=now, reason="demande")
    db.commit()
    assert other.status == RunStatus.CANCELLED
    # Le worker annulé perd la main.
    with pytest.raises(runs.LeaseLost):
        runs.heartbeat(db, dossier.id, other.id, worker="w", now=now, lease=LEASE)
    db.rollback()


def test_backoff_exponentiel_plafonne_avec_gigue() -> None:
    rng = random.Random(7)
    for attempts in range(1, 12):
        ceiling = min(900, 30 * 2 ** (attempts - 1))
        delay = runs.backoff_seconds(attempts, 30, 900, rng)
        assert ceiling // 2 <= delay <= ceiling
    assert runs.backoff_seconds(50, 30, 900, rng) <= 900


def test_journal_en_ajout_seul_et_executions_jamais_supprimees(
    dossier: CompanyFixture, db: Session
) -> None:
    run = _new(db, dossier, utcnow())
    for statement in (
        "UPDATE ai_agent_run_events SET kind = 'x' WHERE run_id = :i",
        "DELETE FROM ai_agent_run_events WHERE run_id = :i",
        "DELETE FROM ai_agent_runs WHERE id = :i",
    ):
        bind_tenant(db, dossier.id)
        with pytest.raises(ProgrammingError, match="permission denied"):
            db.execute(text(statement), {"i": run.id})
        db.rollback()


def test_contraintes_de_coherence_en_base(dossier: CompanyFixture, db: Session) -> None:
    run = _new(db, dossier, utcnow())
    bind_tenant(db, dossier.id)
    # RUNNING sans bail : refusé par la base, quel que soit le code appelant.
    with pytest.raises(IntegrityError):
        db.execute(text("UPDATE ai_agent_runs SET status = 'RUNNING' WHERE id = :i"), {"i": run.id})
    db.rollback()
    bind_tenant(db, dossier.id)
    with pytest.raises(IntegrityError):
        db.execute(text("UPDATE ai_agent_runs SET attempts = 99 WHERE id = :i"), {"i": run.id})
    db.rollback()


def test_isolation_entre_dossiers(make_company: MakeCompany, db: Session) -> None:
    a, b = make_company(), make_company()
    bind_tenant(db, a.id)
    run = _new(db, a, utcnow())
    bind_tenant(db, b.id)
    db.expunge_all()
    assert db.scalar(select(AiAgentRun).where(AiAgentRun.id == run.id)) is None
    assert runs.claim(db, b.id, run.id, worker="w", now=utcnow(), lease=LEASE) is None
    assert runs.due(db, b.id, utcnow() + timedelta(days=1)) == []
    # Même en forçant l'identifiant du dossier A, la RLS refuse la lecture depuis B.
    assert runs.claim(db, a.id, run.id, worker="w", now=utcnow(), lease=LEASE) is None


# --- Exécuteur


@pytest.fixture
def actif(
    make_company: MakeCompany,
    db: Session,
    module_ia: SetModule,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> CompanyFixture:
    # Plage horaire ouverte en permanence : ces tests ne dépendent pas de l'heure.
    monkeypatch.setattr(get_settings(), "ai_agents_window_start_hour", 0)
    monkeypatch.setattr(get_settings(), "ai_agents_window_end_hour", 24)
    company = make_company()
    module_ia(company, True)
    bind_tenant(db, company.id)
    return company


@pytest.fixture
def agents(monkeypatch: pytest.MonkeyPatch) -> dict[tuple[str, int], executor.Agent]:
    registry: dict[tuple[str, int], executor.Agent] = {}
    monkeypatch.setattr(executor, "_REGISTRY", registry)
    return registry


def _execute(db: Session, company: CompanyFixture, run: AiAgentRun) -> str | None:
    return executor.execute(db, company.id, run.id, "w-test")


def test_executeur_issues(
    actif: CompanyFixture, db: Session, agents: dict[tuple[str, int], executor.Agent]
) -> None:
    calls: list[int] = []

    def ok(context: executor.AgentContext) -> executor.Outcome:
        context.step(calls=1)
        context.heartbeat()
        calls.append(context.run.steps_used)
        return "succeeded"

    def to_review(context: executor.AgentContext) -> executor.Outcome:
        context.step()
        return "waiting_review"

    def transient(context: executor.AgentContext) -> executor.Outcome:
        raise executor.RetryableAgentError("service_unavailable")

    def refused(context: executor.AgentContext) -> executor.Outcome:
        raise executor.AgentRefusal("invalid_input")

    def greedy(context: executor.AgentContext) -> executor.Outcome:
        while True:
            context.step()

    agents.update(
        {
            ("ok", 1): ok,
            ("revue", 1): to_review,
            ("transitoire", 1): transient,
            ("refus", 1): refused,
            ("vorace", 1): greedy,
        }
    )
    now = utcnow()
    expected = {
        "ok": RunStatus.SUCCEEDED,
        "revue": RunStatus.WAITING_REVIEW,
        "transitoire": RunStatus.QUEUED,
        "refus": RunStatus.FAILED,
        "vorace": RunStatus.FAILED,
        "inconnu": RunStatus.FAILED,
    }
    for agent, status in expected.items():
        run = _new(db, actif, now, agent=agent, subject_key=f"objet:{agent}")
        assert _execute(db, actif, run) == status, agent
        bind_tenant(db, actif.id)
        db.refresh(run)
        assert run.status == status
        assert run.lease_owner is None
    assert calls == [1]
    codes = {
        agent: code
        for agent, code in db.execute(select(AiAgentRun.agent, AiAgentRun.last_error_code))
    }
    assert codes["vorace"] == "budget_exhausted"
    assert codes["inconnu"] == "unknown_agent"
    assert codes["transitoire"] == "service_unavailable"


def test_executeur_message_double_sans_effet(
    actif: CompanyFixture, db: Session, agents: dict[tuple[str, int], executor.Agent]
) -> None:
    seen: list[uuid.UUID] = []

    def ok(context: executor.AgentContext) -> executor.Outcome:
        seen.append(context.run.id)
        return "succeeded"

    agents[("ok", 1)] = ok
    run = _new(db, actif, utcnow(), agent="ok")
    assert _execute(db, actif, run) == RunStatus.SUCCEEDED
    bind_tenant(db, actif.id)
    assert _execute(db, actif, run) is None
    assert seen == [run.id]


def test_executeur_annule_si_module_desactive(
    actif: CompanyFixture,
    db: Session,
    agents: dict[tuple[str, int], executor.Agent],
    module_ia: SetModule,  # noqa: F811
) -> None:
    agents[("ok", 1)] = lambda context: "succeeded"
    run = _new(db, actif, utcnow(), agent="ok")
    module_ia(actif, False)
    bind_tenant(db, actif.id)
    assert _execute(db, actif, run) is None
    bind_tenant(db, actif.id)
    db.refresh(run)
    assert run.status == RunStatus.CANCELLED


def test_coupe_circuit_global(
    actif: CompanyFixture,
    db: Session,
    agents: dict[tuple[str, int], executor.Agent],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    agents[("ok", 1)] = lambda context: "succeeded"
    run = _new(db, actif, utcnow(), agent="ok")
    sent: list[tuple[str, str]] = []
    monkeypatch.setattr(tasks.run_agent, "send", lambda *args: sent.append(args))

    assert get_settings().ai_agents_enabled is False  # désactivé par défaut
    tasks.scan_agent_runs()
    tasks.run_agent(str(actif.id), str(run.id))
    bind_tenant(db, actif.id)
    db.refresh(run)
    assert (sent, run.status) == ([], RunStatus.QUEUED)

    monkeypatch.setattr(get_settings(), "ai_agents_enabled", True)
    tasks.scan_agent_runs()
    assert (str(actif.id), str(run.id)) in sent
    tasks.run_agent(str(actif.id), str(run.id))
    bind_tenant(db, actif.id)
    db.refresh(run)
    assert run.status == RunStatus.SUCCEEDED
