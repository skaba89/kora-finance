"""Orchestrateur durable des agents IA (A03) : cycle de vie d'une exécution.

L'état vit en base (`ai_agent_runs`, sous RLS), la file Redis ne transporte que des
identifiants : un message perdu est retrouvé par le balayage, un message doublé ne
fait rien de plus.

États : QUEUED → RUNNING → SUCCEEDED | WAITING_REVIEW | QUEUED (réessai) | FAILED ;
CANCELLED depuis tout état non terminal ; WAITING_REVIEW → SUCCEEDED par une personne.

- **Aucune double exécution.** La prise d'une exécution verrouille sa ligne
  (`FOR UPDATE SKIP LOCKED`) et pose un bail daté ; seul le titulaire d'un bail valide
  peut avancer l'exécution. Un worker mort laisse expirer son bail : l'exécution est
  reprise, et l'ancien titulaire, s'il se réveille, perd la main (`LeaseLost`).
- **Réessais bornés.** Délai exponentiel plafonné avec gigue ; au-delà de
  `max_attempts` ou de l'échéance, l'exécution passe en FAILED (lettre morte), tracée.
- **Budgets.** Étapes et appels au modèle comptés en base ; tout dépassement arrête
  l'exécution (`BudgetExhausted`).
- **Journal en ajout seul** de chaque transition (`ai_agent_run_events`).
"""

from __future__ import annotations

import random
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from kora.core.errors import ConflictError
from kora.models.agents import TERMINAL, AiAgentRun, AiAgentRunEvent, RunStatus

DEFAULT_MAX_ATTEMPTS = 3
DEFAULT_MAX_STEPS = 3
DEFAULT_MAX_CALLS = 3


class LeaseLost(Exception):  # noqa: N818  (nom métier, pas une erreur de programmation)
    """Le worker n'est plus titulaire d'un bail valide : il doit s'arrêter sans écrire."""


class BudgetExhausted(Exception):  # noqa: N818
    """Le budget d'étapes ou d'appels de l'exécution est épuisé."""


@dataclass(frozen=True)
class RunSpec:
    """Demande d'exécution : agent et version, objet traité, politique et modèle figés."""

    agent: str
    version: int
    subject_key: str
    policy_version: str
    model_digest: str | None = None
    snapshot: dict[str, Any] = field(default_factory=dict)
    requested_by: uuid.UUID | None = None
    max_attempts: int = DEFAULT_MAX_ATTEMPTS
    max_steps: int = DEFAULT_MAX_STEPS
    max_calls: int = DEFAULT_MAX_CALLS


def backoff_seconds(attempts: int, base: int, cap: int, rng: random.Random | None = None) -> int:
    """Délai avant le réessai n° `attempts` (≥ 1) : `base × 2^(attempts-1)` plafonné à
    `cap`, puis gigue entre 50 % et 100 % pour étaler les reprises simultanées."""
    ceiling = min(cap, base * 2 ** max(attempts - 1, 0))
    jitter = (rng or random).uniform(0.5, 1.0)
    return max(1, int(ceiling * jitter))


def _event(
    session: Session,
    run: AiAgentRun,
    *,
    kind: str,
    previous: str | None,
    actor: str,
    detail: dict[str, Any] | None = None,
) -> None:
    session.add(
        AiAgentRunEvent(
            tenant_id=run.tenant_id,
            run_id=run.id,
            kind=kind,
            from_status=previous,
            to_status=run.status,
            actor=actor,
            detail=detail or {},
        )
    )


def record(
    session: Session,
    tenant_id: uuid.UUID,
    run_id: uuid.UUID,
    worker: str,
    now: datetime,
    *,
    kind: str,
    detail: dict[str, Any],
) -> None:
    """Ajoute au journal, par le titulaire du bail, un événement sans changement d'état
    (appel d'outil, refus) ; `LeaseLost` s'il n'a plus la main."""
    run = _owned(session, tenant_id, run_id, worker, now)
    _event(session, run, kind=kind, previous=run.status, actor=worker, detail=detail)


def _finish(
    session: Session,
    run: AiAgentRun,
    *,
    status: str,
    kind: str,
    actor: str,
    now: datetime,
    detail: dict[str, Any] | None = None,
) -> None:
    previous = run.status
    run.status = status
    run.lease_owner = None
    run.lease_expires_at = None
    run.finished_at = now
    run.updated_at = now
    _event(session, run, kind=kind, previous=previous, actor=actor, detail=detail)


def create(
    session: Session, tenant_id: uuid.UUID, spec: RunSpec, now: datetime, deadline: timedelta
) -> tuple[AiAgentRun, bool]:
    """Crée l'exécution, ou renvoie celle qui existe déjà pour le même agent, la même
    version et le même objet (deuxième valeur : vrai si créée maintenant)."""
    run_id = uuid.uuid4()
    inserted = session.execute(
        insert(AiAgentRun)
        .values(
            id=run_id,
            tenant_id=tenant_id,
            agent=spec.agent,
            agent_version=spec.version,
            subject_key=spec.subject_key,
            status=RunStatus.QUEUED,
            policy_version=spec.policy_version,
            model_digest=spec.model_digest,
            input_snapshot=spec.snapshot,
            requested_by_user_id=spec.requested_by,
            attempts=0,
            max_attempts=spec.max_attempts,
            steps_used=0,
            max_steps=spec.max_steps,
            calls_used=0,
            max_calls=spec.max_calls,
            not_before=now,
            deadline_at=now + deadline,
            created_at=now,
            updated_at=now,
        )
        .on_conflict_do_nothing(
            index_elements=["tenant_id", "agent", "agent_version", "subject_key"]
        )
        .returning(AiAgentRun.id)
    ).scalar_one_or_none()
    if inserted is None:
        existing = session.execute(
            select(AiAgentRun).where(
                AiAgentRun.tenant_id == tenant_id,
                AiAgentRun.agent == spec.agent,
                AiAgentRun.agent_version == spec.version,
                AiAgentRun.subject_key == spec.subject_key,
            )
        ).scalar_one()
        return existing, False
    run = session.get_one(AiAgentRun, run_id)
    _event(session, run, kind="created", previous=None, actor=_requester(spec.requested_by))
    return run, True


def _requester(user_id: uuid.UUID | None) -> str:
    return f"user:{user_id}" if user_id else "system"


def claim(
    session: Session,
    tenant_id: uuid.UUID,
    run_id: uuid.UUID,
    *,
    worker: str,
    now: datetime,
    lease: timedelta,
) -> AiAgentRun | None:
    """Prend l'exécution pour `worker`, ou renvoie None si elle n'est pas à prendre :
    verrouillée par un autre worker, pas encore due, bail en cours, déjà terminée.
    Une exécution dont l'échéance est passée ou les tentatives épuisées passe en FAILED."""
    run = session.execute(
        select(AiAgentRun)
        .where(AiAgentRun.tenant_id == tenant_id, AiAgentRun.id == run_id)
        .with_for_update(skip_locked=True)
    ).scalar_one_or_none()
    if run is None or not _ready(run, now):
        return None
    resumed = run.status == RunStatus.RUNNING  # bail expiré : titulaire présumé mort
    expired = _expiry(run, now)
    if expired is not None:
        _finish(session, run, status=RunStatus.FAILED, kind=expired, actor=worker, now=now)
        if expired == "deadline_exceeded":
            run.last_error_code = expired
        else:
            run.last_error_code = run.last_error_code or "attempts_exhausted"
        return None
    previous = run.status
    run.status = RunStatus.RUNNING
    run.attempts += 1
    run.lease_owner = worker
    run.lease_expires_at = now + lease
    run.heartbeat_at = now
    run.updated_at = now
    detail: dict[str, Any] = {"attempt": run.attempts}
    if resumed:
        detail["resumed_after_lease_expiry"] = True
    _event(session, run, kind="claimed", previous=previous, actor=worker, detail=detail)
    return run


def _ready(run: AiAgentRun, now: datetime) -> bool:
    """Prenable : en file et dû, ou en cours avec un bail expiré."""
    if run.status == RunStatus.QUEUED:
        return run.not_before <= now
    if run.status == RunStatus.RUNNING:
        return run.lease_expires_at is None or run.lease_expires_at <= now
    return False


def _expiry(run: AiAgentRun, now: datetime) -> str | None:
    """Motif de lettre morte à la prise : échéance passée ou tentatives épuisées."""
    if now >= run.deadline_at:
        return "deadline_exceeded"
    if run.attempts >= run.max_attempts:
        return "dead_letter"
    return None


def _owned(
    session: Session, tenant_id: uuid.UUID, run_id: uuid.UUID, worker: str, now: datetime
) -> AiAgentRun:
    """Relit et verrouille l'exécution ; refuse si `worker` n'a plus de bail valide."""
    run = session.execute(
        select(AiAgentRun)
        .where(AiAgentRun.tenant_id == tenant_id, AiAgentRun.id == run_id)
        .with_for_update()
    ).scalar_one_or_none()
    if (
        run is None
        or run.status != RunStatus.RUNNING
        or run.lease_owner != worker
        or run.lease_expires_at is None
        or run.lease_expires_at <= now
    ):
        raise LeaseLost
    return run


def heartbeat(
    session: Session,
    tenant_id: uuid.UUID,
    run_id: uuid.UUID,
    *,
    worker: str,
    now: datetime,
    lease: timedelta,
) -> None:
    """Prolonge le bail du titulaire ; `LeaseLost` s'il l'a perdu."""
    run = _owned(session, tenant_id, run_id, worker, now)
    run.lease_expires_at = now + lease
    run.heartbeat_at = now
    run.updated_at = now


def consume(
    session: Session,
    tenant_id: uuid.UUID,
    run_id: uuid.UUID,
    worker: str,
    now: datetime,
    *,
    steps: int = 0,
    calls: int = 0,
) -> None:
    """Décompte une étape ou un appel au modèle AVANT de l'effectuer : au-delà du budget,
    `BudgetExhausted`, et rien n'est consommé."""
    run = _owned(session, tenant_id, run_id, worker, now)
    if run.steps_used + steps > run.max_steps or run.calls_used + calls > run.max_calls:
        raise BudgetExhausted
    run.steps_used += steps
    run.calls_used += calls
    run.updated_at = now


def succeed(
    session: Session,
    tenant_id: uuid.UUID,
    run_id: uuid.UUID,
    worker: str,
    now: datetime,
    *,
    needs_review: bool,
) -> AiAgentRun:
    """Fin d'exécution par son titulaire : SUCCEEDED, ou WAITING_REVIEW si le résultat
    attend une validation humaine (proposition, brouillon)."""
    run = _owned(session, tenant_id, run_id, worker, now)
    if needs_review:
        previous = run.status
        run.status = RunStatus.WAITING_REVIEW
        run.lease_owner = None
        run.lease_expires_at = None
        run.updated_at = now
        _event(session, run, kind="waiting_review", previous=previous, actor=worker)
    else:
        _finish(session, run, status=RunStatus.SUCCEEDED, kind="succeeded", actor=worker, now=now)
    return run


def fail(
    session: Session,
    tenant_id: uuid.UUID,
    run_id: uuid.UUID,
    worker: str,
    now: datetime,
    *,
    error_code: str,
    retryable: bool,
    backoff: timedelta,
) -> AiAgentRun:
    """Échec d'une tentative : réessai différé si l'erreur est transitoire et qu'il reste
    des tentatives avant l'échéance, sinon FAILED (lettre morte)."""
    run = _owned(session, tenant_id, run_id, worker, now)
    run.last_error_code = error_code[:64]
    retry_at = now + backoff
    if retryable and run.attempts < run.max_attempts and retry_at < run.deadline_at:
        previous = run.status
        run.status = RunStatus.QUEUED
        run.lease_owner = None
        run.lease_expires_at = None
        run.not_before = retry_at
        run.updated_at = now
        _event(
            session,
            run,
            kind="retry_scheduled",
            previous=previous,
            actor=worker,
            detail={"error": run.last_error_code, "retry_at": retry_at.isoformat()},
        )
    else:
        kind = "failed" if not retryable else "dead_letter"
        _finish(
            session,
            run,
            status=RunStatus.FAILED,
            kind=kind,
            actor=worker,
            now=now,
            detail={"error": run.last_error_code},
        )
    return run


def cancel(
    session: Session,
    tenant_id: uuid.UUID,
    run_id: uuid.UUID,
    *,
    actor: str,
    now: datetime,
    reason: str,
) -> AiAgentRun:
    """Annule une exécution non terminée (personne, coupe-circuit, dossier inactif) ; un
    worker en cours perd son bail et s'arrête au prochain contrôle."""
    run = session.execute(
        select(AiAgentRun)
        .where(AiAgentRun.tenant_id == tenant_id, AiAgentRun.id == run_id)
        .with_for_update()
    ).scalar_one_or_none()
    if run is None:
        raise ConflictError("Exécution introuvable dans ce dossier.")
    if run.status in TERMINAL:
        raise ConflictError("Cette exécution est déjà terminée.")
    _finish(
        session,
        run,
        status=RunStatus.CANCELLED,
        kind="cancelled",
        actor=actor,
        now=now,
        detail={"reason": reason[:200]},
    )
    return run


def review_done(
    session: Session, tenant_id: uuid.UUID, run_id: uuid.UUID, user_id: uuid.UUID, now: datetime
) -> AiAgentRun:
    """Une personne a traité le résultat en attente de revue : l'exécution est terminée.
    Les droits de cette personne sont contrôlés par l'appelant (route métier)."""
    run = session.execute(
        select(AiAgentRun)
        .where(AiAgentRun.tenant_id == tenant_id, AiAgentRun.id == run_id)
        .with_for_update()
    ).scalar_one_or_none()
    if run is None or run.status != RunStatus.WAITING_REVIEW:
        raise ConflictError("Cette exécution n'attend pas de revue.")
    _finish(
        session, run, status=RunStatus.SUCCEEDED, kind="reviewed", actor=f"user:{user_id}", now=now
    )
    return run


def due(session: Session, tenant_id: uuid.UUID, now: datetime, limit: int = 50) -> list[uuid.UUID]:
    """Exécutions à (re)lancer : en file et dues, ou en cours avec un bail expiré."""
    return list(
        session.scalars(
            select(AiAgentRun.id)
            .where(
                AiAgentRun.tenant_id == tenant_id,
                or_(
                    (AiAgentRun.status == RunStatus.QUEUED) & (AiAgentRun.not_before <= now),
                    (AiAgentRun.status == RunStatus.RUNNING) & (AiAgentRun.lease_expires_at <= now),
                ),
            )
            .order_by(AiAgentRun.not_before)
            .limit(limit)
        )
    )
