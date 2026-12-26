"""Revue humaine des agents (A03c) : ce que les routes exposent et décident.

- lecture des exécutions, de leur journal et de leurs propositions (la file
  d'exception = exécutions en échec et propositions en attente) ;
- décision sur une proposition (`proposals.approve` / `reject`), tracée dans l'audit
  chaîné du dossier ;
- annulation d'une exécution par une personne : ses propositions en attente sont
  rejetées avec elle, pour qu'aucune ne reste approuvable.

Le contenu des propositions vient d'un modèle : il est renvoyé tel quel, comme une
donnée à afficher, jamais interprété.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from kora.ai.agents import proposals, runs
from kora.audit.service import record_event
from kora.core.errors import NotFoundError
from kora.models.agents import (
    AiAgentProposal,
    AiAgentRun,
    AiAgentRunEvent,
    ProposalStatus,
)
from kora.models.identity import User
from kora.tenancy.module_config import require_enabled_module
from kora.tenancy.modules import Module


@dataclass(frozen=True)
class RunDetail:
    run: AiAgentRun
    events: list[AiAgentRunEvent]
    proposals: list[AiAgentProposal]


def list_runs(
    session: Session, tenant_id: uuid.UUID, status: str | None, limit: int, offset: int
) -> tuple[list[tuple[AiAgentRun, int]], int]:
    """Exécutions les plus récentes d'abord, avec leur nombre de propositions en attente."""
    pending = (
        select(func.count())
        .select_from(AiAgentProposal)
        .where(
            AiAgentProposal.tenant_id == AiAgentRun.tenant_id,
            AiAgentProposal.run_id == AiAgentRun.id,
            AiAgentProposal.status == ProposalStatus.PENDING,
        )
        .scalar_subquery()
    )
    query = select(AiAgentRun, pending).where(AiAgentRun.tenant_id == tenant_id)
    count = select(func.count()).select_from(AiAgentRun).where(AiAgentRun.tenant_id == tenant_id)
    if status is not None:
        query = query.where(AiAgentRun.status == status)
        count = count.where(AiAgentRun.status == status)
    rows = session.execute(
        query.order_by(AiAgentRun.created_at.desc(), AiAgentRun.id).limit(limit).offset(offset)
    ).all()
    return [(run, waiting) for run, waiting in rows], session.execute(count).scalar_one()


def get_run(session: Session, tenant_id: uuid.UUID, run_id: uuid.UUID) -> RunDetail:
    run = session.execute(
        select(AiAgentRun).where(AiAgentRun.tenant_id == tenant_id, AiAgentRun.id == run_id)
    ).scalar_one_or_none()
    if run is None:
        raise NotFoundError("Exécution introuvable.")
    events = session.scalars(
        select(AiAgentRunEvent)
        .where(AiAgentRunEvent.tenant_id == tenant_id, AiAgentRunEvent.run_id == run_id)
        .order_by(AiAgentRunEvent.id)
    ).all()
    found = session.scalars(
        select(AiAgentProposal)
        .where(AiAgentProposal.tenant_id == tenant_id, AiAgentProposal.run_id == run_id)
        .order_by(AiAgentProposal.created_at, AiAgentProposal.id)
    ).all()
    return RunDetail(run=run, events=list(events), proposals=list(found))


def list_proposals(
    session: Session, tenant_id: uuid.UUID, status: str | None, limit: int, offset: int
) -> tuple[list[AiAgentProposal], int]:
    query = select(AiAgentProposal).where(AiAgentProposal.tenant_id == tenant_id)
    count = (
        select(func.count())
        .select_from(AiAgentProposal)
        .where(AiAgentProposal.tenant_id == tenant_id)
    )
    if status is not None:
        query = query.where(AiAgentProposal.status == status)
        count = count.where(AiAgentProposal.status == status)
    rows = session.scalars(
        query.order_by(AiAgentProposal.created_at.desc(), AiAgentProposal.id)
        .limit(limit)
        .offset(offset)
    ).all()
    return list(rows), session.execute(count).scalar_one()


def decide(
    session: Session,
    tenant_id: uuid.UUID,
    proposal_id: uuid.UUID,
    user: User,
    now: datetime,
    *,
    approve: bool,
    ip_address: str | None,
    reason: str | None = None,
) -> tuple[proposals.Decision, AiAgentProposal]:
    require_enabled_module(session, tenant_id, Module.AI)
    if approve:
        decision = proposals.approve(session, tenant_id, proposal_id, user, now)
    else:
        decision = proposals.reject(session, tenant_id, proposal_id, user, now, reason=reason)
    action = {
        ProposalStatus.APPROVED: "ai_agent_proposal.approved",
        ProposalStatus.REJECTED: "ai_agent_proposal.rejected",
        ProposalStatus.STALE: "ai_agent_proposal.stale",
        ProposalStatus.PENDING: "ai_agent_proposal.first_approval",
    }[decision.status]
    proposal = session.get_one(AiAgentProposal, proposal_id)
    record_event(
        session,
        action=action,
        entity_type="ai_agent_proposal",
        entity_id=proposal_id,
        payload={
            "execution": str(proposal.run_id),
            "outil": proposal.tool,
            "nature": proposal.kind,
            "objet": proposal.target_type,
            **({"motif": proposal.decision_reason} if proposal.decision_reason else {}),
        },
        actor_user_id=user.id,
        ip_address=ip_address,
    )
    session.commit()
    return decision, proposal


def cancel_run(
    session: Session,
    tenant_id: uuid.UUID,
    run_id: uuid.UUID,
    user: User,
    now: datetime,
    *,
    ip_address: str | None,
) -> RunDetail:
    """Annule l'exécution et rejette ses propositions en attente, au nom de `user`."""
    get_run(session, tenant_id, run_id)  # 404 avant tout
    runs.cancel(
        session, tenant_id, run_id, actor=f"user:{user.id}", now=now, reason="cancelled_by_user"
    )
    waiting = session.scalars(
        select(AiAgentProposal)
        .where(
            AiAgentProposal.tenant_id == tenant_id,
            AiAgentProposal.run_id == run_id,
            AiAgentProposal.status == ProposalStatus.PENDING,
        )
        .with_for_update()
    ).all()
    for proposal in waiting:
        proposal.status = ProposalStatus.REJECTED
        proposal.decided_by_user_id = user.id
        proposal.decided_at = now
        proposal.updated_at = now
    record_event(
        session,
        action="ai_agent_run.cancelled",
        entity_type="ai_agent_run",
        entity_id=run_id,
        payload={"propositions_rejetees": len(waiting)},
        actor_user_id=user.id,
        ip_address=ip_address,
    )
    session.commit()
    return get_run(session, tenant_id, run_id)
