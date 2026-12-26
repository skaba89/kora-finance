"""Pause d'un agent pour un dossier (A10b).

Coupe-circuit fin, à côté du coupe-circuit global (`KORA_AI_AGENTS_ENABLED`) et du module
« Assistant IA » du dossier : une personne qui peut annuler une exécution peut aussi
suspendre un agent pour son dossier. Pendant la pause, `executor.submit` ne crée rien et
`executor.execute` annule l'exécution en file (`agent_paused`) au lieu de la lancer ; les
propositions déjà écrites restent à décider. Pause et reprise sont auditées.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from kora.ai.agents import executor
from kora.audit.service import record_event
from kora.core.errors import NotFoundError
from kora.models.agents import AiAgentPause
from kora.models.identity import User


@dataclass(frozen=True, slots=True)
class AgentState:
    agent: str
    paused: bool
    paused_at: datetime | None
    paused_by_user_id: uuid.UUID | None


def _known(agent: str) -> None:
    executor.load_agents()
    if agent not in {name for name, _ in executor.registered()}:
        raise NotFoundError("Agent inconnu.")


def states(session: Session, tenant_id: uuid.UUID) -> list[AgentState]:
    """Agents inscrits (une ligne par nom, toutes versions confondues) et leur pause."""
    executor.load_agents()
    pauses = {
        p.agent: p
        for p in session.scalars(select(AiAgentPause).where(AiAgentPause.tenant_id == tenant_id))
    }
    result = []
    for name in sorted({name for name, _ in executor.registered()}):
        pause = pauses.get(name)
        result.append(
            AgentState(
                agent=name,
                paused=pause is not None,
                paused_at=pause.created_at if pause else None,
                paused_by_user_id=pause.paused_by_user_id if pause else None,
            )
        )
    return result


def set_paused(
    session: Session,
    tenant_id: uuid.UUID,
    agent: str,
    user: User,
    now: datetime,
    *,
    paused: bool,
    ip_address: str | None,
) -> AgentState:
    """Met en pause ou reprend `agent` pour le dossier ; idempotent (une seconde pause ou
    une reprise sans pause ne change rien et n'écrit rien dans l'audit)."""
    _known(agent)
    if paused:
        changed = session.execute(
            insert(AiAgentPause)
            .values(
                id=uuid.uuid4(),
                tenant_id=tenant_id,
                agent=agent,
                paused_by_user_id=user.id,
                created_at=now,
            )
            .on_conflict_do_nothing(index_elements=["tenant_id", "agent"])
            .returning(AiAgentPause.id)
        ).first()
    else:
        changed = session.execute(
            delete(AiAgentPause)
            .where(AiAgentPause.tenant_id == tenant_id, AiAgentPause.agent == agent)
            .returning(AiAgentPause.id)
        ).first()
    if changed is not None:
        record_event(
            session,
            action="ai_agent.paused" if paused else "ai_agent.resumed",
            entity_type="ai_agent",
            entity_id=None,
            payload={"agent": agent},
            actor_user_id=user.id,
            ip_address=ip_address,
        )
    session.commit()
    return next(s for s in states(session, tenant_id) if s.agent == agent)
