"""Exécuteur des agents (A03) : prend une exécution, lance l'agent inscrit, consigne l'issue.

Le registre est **fermé** : seul un agent inscrit dans le code (`register`) peut
tourner ; un nom d'agent venu de la base ou d'un message n'ouvre rien d'autre.

À chaque prise, le dossier est revérifié (non archivé, module « ai » actif) : un dossier
désactivé entre la création et l'exécution annule l'exécution au lieu de la lancer.
"""

from __future__ import annotations

import logging
import socket
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.ai.agents import runs, tools
from kora.core.config import get_settings
from kora.models.agents import TERMINAL, AiAgentPause, AiAgentRun
from kora.models.common import utcnow
from kora.tenancy.module_config import effective_modules
from kora.tenancy.modules import Module, ModuleStatus

logger = logging.getLogger(__name__)

Outcome = Literal["succeeded", "waiting_review"]


class RetryableAgentError(Exception):
    """Erreur transitoire (service indisponible, délai dépassé) : l'exécution sera
    réessayée plus tard, dans la limite de ses tentatives et de son échéance."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class AgentRefusal(Exception):  # noqa: N818
    """Refus définitif (entrée invalide, objet introuvable) : pas de réessai."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass
class AgentContext:
    """Ce que reçoit un agent : sa session liée au dossier, l'exécution, et les seules
    opérations d'orchestration permises (battement, décompte du budget)."""

    session: Session
    run: AiAgentRun
    worker: str

    def heartbeat(self, *, at_least_seconds: int = 0) -> None:
        """Prolonge le bail ; `at_least_seconds` : au moins cette durée, avant un appel
        long (passerelle, modèle) qui ne peut pas battre pendant qu'il attend."""
        lease = max(_lease(), timedelta(seconds=at_least_seconds))
        runs.heartbeat(
            self.session,
            self.run.tenant_id,
            self.run.id,
            worker=self.worker,
            now=utcnow(),
            lease=lease,
        )
        self.session.commit()

    def call_tool(self, name: str, arguments: object) -> tools.ToolResult:
        """Appelle un outil du catalogue, si l'agent l'a déclaré à son inscription ; tous
        les contrôles sont faits côté serveur (`tools.invoke`), quoi que demande le modèle."""
        allowed = _ALLOWED_TOOLS.get((self.run.agent, self.run.agent_version), frozenset())
        return tools.invoke(self, allowed, name, arguments)

    def record(self, kind: str, detail: dict[str, Any]) -> None:
        """Ajoute au journal un événement de l'agent (sans changement d'état ni contenu
        métier : des comptes, des codes)."""
        runs.record(
            self.session,
            self.run.tenant_id,
            self.run.id,
            self.worker,
            utcnow(),
            kind=kind,
            detail=detail,
        )
        self.session.commit()

    def step(self, *, calls: int = 0) -> None:
        """Décompte une étape (et `calls` appels au modèle) avant de l'effectuer."""
        runs.consume(
            self.session,
            self.run.tenant_id,
            self.run.id,
            self.worker,
            utcnow(),
            steps=1,
            calls=calls,
        )
        self.session.commit()


Agent = Callable[[AgentContext], Outcome]
_REGISTRY: dict[tuple[str, int], Agent] = {}
# Outils que chaque agent peut demander : fixés à l'inscription, jamais par le modèle.
_ALLOWED_TOOLS: dict[tuple[str, int], frozenset[str]] = {}


def register(
    name: str, version: int, *, tools_allowed: frozenset[str] = frozenset()
) -> Callable[[Agent], Agent]:
    def decorator(agent: Agent) -> Agent:
        key = (name, version)
        if key in _REGISTRY:
            raise RuntimeError(f"agent déjà inscrit : {name} v{version}")
        unknown = tools_allowed - set(tools.catalogue())
        if unknown:
            raise RuntimeError(f"outils inconnus pour {name} v{version} : {sorted(unknown)}")
        _REGISTRY[key] = agent
        _ALLOWED_TOOLS[key] = tools_allowed
        return agent

    return decorator


def registered() -> frozenset[tuple[str, int]]:
    return frozenset(_REGISTRY)


def _lease() -> timedelta:
    return timedelta(seconds=get_settings().ai_agents_lease_seconds)


def _backoff(attempts: int) -> timedelta:
    settings = get_settings()
    return timedelta(
        seconds=runs.backoff_seconds(
            attempts,
            settings.ai_agents_backoff_base_seconds,
            settings.ai_agents_backoff_max_seconds,
        )
    )


def in_window(now: datetime) -> bool:
    settings = get_settings()
    return runs.in_window(
        now, settings.ai_agents_window_start_hour, settings.ai_agents_window_end_hour
    )


def worker_id() -> str:
    return f"{socket.gethostname()[:64]}:{uuid.uuid4().hex[:12]}"


def is_paused(session: Session, tenant_id: uuid.UUID, agent: str) -> bool:
    """Agent mis en pause pour ce dossier (A10b, `ai/agents/pauses.py`)."""
    found = session.scalar(
        select(AiAgentPause.id).where(
            AiAgentPause.tenant_id == tenant_id, AiAgentPause.agent == agent
        )
    )
    return found is not None


def submit(
    session: Session, tenant_id: uuid.UUID, spec: runs.RunSpec
) -> tuple[AiAgentRun, bool] | None:
    """Seule entrée pour demander une exécution (déclencheur, route, planificateur).

    None si le coupe-circuit global, le module « ai » du dossier ou la pause de l'agent
    pour ce dossier l'interdit (rien n'est créé) ; `runs.QuotaExceeded` au-delà du
    plafond quotidien du dossier. L'échéance est celle des réglages. La session doit être
    liée au dossier ; l'appelant valide."""
    settings = get_settings()
    if not settings.ai_agents_enabled:
        return None
    if effective_modules(session, tenant_id)[Module.AI] != ModuleStatus.ENABLED:
        return None
    if is_paused(session, tenant_id, spec.agent):
        return None
    return runs.create(
        session,
        tenant_id,
        spec,
        utcnow(),
        timedelta(seconds=settings.ai_agents_deadline_seconds),
        daily_quota=settings.ai_agents_daily_runs_per_dossier,
    )


def load_agents() -> None:
    """Inscrit les agents livrés (import de leurs modules). Idempotent : un module n'est
    chargé qu'une fois par processus."""
    from kora.ai.agents import (  # noqa: F401, PLC0415  (cycle d'import)
        collections,
        data_quality,
        finance_report,
        pieces,
        reconciliation,
    )


def execute(session: Session, tenant_id: uuid.UUID, run_id: uuid.UUID, worker: str) -> str | None:
    """Lance une exécution si elle est à prendre ; renvoie son état après la tentative,
    ou None si elle n'a pas été prise. La session doit être liée au dossier."""
    load_agents()
    now = utcnow()
    if not in_window(now):
        return None  # hors plage : l'exécution attend, elle sera reprise par le balayage
    if effective_modules(session, tenant_id)[Module.AI] != ModuleStatus.ENABLED:
        _cancel_if_open(session, tenant_id, run_id, "module_disabled")
        return None
    queued = session.get(AiAgentRun, run_id)
    if (
        queued is not None
        and queued.tenant_id == tenant_id
        and is_paused(session, tenant_id, queued.agent)
    ):
        _cancel_if_open(session, tenant_id, run_id, "agent_paused")
        return None
    run = runs.claim(session, tenant_id, run_id, worker=worker, now=now, lease=_lease())
    session.commit()
    if run is None:
        return None
    agent = _REGISTRY.get((run.agent, run.agent_version))
    if agent is None:
        return _failed(session, tenant_id, run_id, worker, "unknown_agent", retryable=False)
    return _attempt(session, AgentContext(session=session, run=run, worker=worker), agent)


def _cancel_if_open(session: Session, tenant_id: uuid.UUID, run_id: uuid.UUID, reason: str) -> None:
    run = session.get(AiAgentRun, run_id)
    if run is not None and run.tenant_id == tenant_id and run.status not in TERMINAL:
        runs.cancel(session, tenant_id, run_id, actor="system", now=utcnow(), reason=reason)
        session.commit()


def _attempt(session: Session, context: AgentContext, agent: Agent) -> str | None:
    """Lance l'agent et consigne l'issue ; toute erreur annule d'abord le travail en cours
    (rollback) avant d'être tracée sur l'exécution."""
    tenant_id, run_id, worker = context.run.tenant_id, context.run.id, context.worker
    failure: tuple[str, bool] | None = None
    outcome: Outcome | None = None
    try:
        outcome = agent(context)
    except runs.LeaseLost:
        session.rollback()
        logger.warning("bail perdu, exécution abandonnée", extra={"execution": str(run_id)})
        return None
    except runs.BudgetExhausted:
        failure = ("budget_exhausted", False)
    except tools.ToolDenied as exc:
        failure = (exc.code, False)
    except AgentRefusal as exc:
        failure = (exc.code, False)
    except RetryableAgentError as exc:
        failure = (exc.code, True)
    except Exception:
        logger.exception("agent en erreur", extra={"execution": str(run_id)})
        failure = ("unexpected_error", True)
    if failure is not None:
        session.rollback()
        return _failed(session, tenant_id, run_id, worker, failure[0], retryable=failure[1])
    try:
        done = runs.succeed(
            session,
            tenant_id,
            run_id,
            worker,
            utcnow(),
            needs_review=outcome == "waiting_review",
        )
    except runs.LeaseLost:
        session.rollback()
        logger.warning("bail perdu avant la fin, issue ignorée", extra={"execution": str(run_id)})
        return None
    session.commit()
    return done.status


def _failed(
    session: Session,
    tenant_id: uuid.UUID,
    run_id: uuid.UUID,
    worker: str,
    code: str,
    *,
    retryable: bool,
) -> str | None:
    try:
        run = runs.fail(
            session,
            tenant_id,
            run_id,
            worker,
            utcnow(),
            error_code=code,
            retryable=retryable,
            backoff=_backoff(_attempts(session, tenant_id, run_id)),
        )
    except runs.LeaseLost:
        session.rollback()
        return None
    session.commit()
    return run.status


def _attempts(session: Session, tenant_id: uuid.UUID, run_id: uuid.UUID) -> int:
    run = session.get(AiAgentRun, run_id)
    return run.attempts if run is not None and run.tenant_id == tenant_id else 1
