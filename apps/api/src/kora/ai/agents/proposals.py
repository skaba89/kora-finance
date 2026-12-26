"""Décision humaine sur les propositions des agents (A03b).

Une proposition (`ai_agent_proposals`) n'a aucun effet par elle-même. Pour l'approuver :
- la personne est active et détient, sur ce dossier, la permission exigée par la
  proposition (relue à chaque décision, pas au moment de la proposition) ;
- l'objet visé n'a pas changé depuis la proposition : sa version courante, lue par le
  résolveur inscrit pour son type, doit égaler la version figée ; sinon la proposition
  passe à STALE et ne pourra plus être approuvée ;
- double contrôle si `approvals_required = 2` : deux personnes distinctes (la base le
  vérifie aussi, contrainte `four_eyes`) ;
- la ligne est verrouillée : deux décisions simultanées ne s'additionnent pas.

Une proposition approuvée n'est pas encore appliquée : l'application à l'objet métier
(brouillon d'écriture, catégorisation…) relève de chaque agent (A04 et suivants), par la
route métier habituelle et ses propres contrôles. Quand plus aucune proposition d'une
exécution n'attend de décision, l'exécution en revue est terminée.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from kora.ai.agents import runs
from kora.core.errors import ConflictError, ForbiddenError, NotFoundError
from kora.models.agents import AiAgentProposal, AiAgentRun, ProposalStatus, RunStatus
from kora.models.identity import User
from kora.tenancy.access import resolve_role
from kora.tenancy.permissions import Permission, permissions_for

# Version courante d'un objet visé, par type ; None si l'objet n'existe plus.
VersionResolver = Callable[[Session, uuid.UUID, uuid.UUID | None], str | None]
_RESOLVERS: dict[str, VersionResolver] = {}


def register_target(target_type: str, resolver: VersionResolver) -> None:
    if target_type in _RESOLVERS:
        raise RuntimeError(f"type d'objet déjà inscrit : {target_type}")
    _RESOLVERS[target_type] = resolver


# Effet d'une approbation définitive, par nature de proposition : exécuté dans la même
# transaction que la décision (un refus annule tout). Sans effet inscrit, l'approbation
# ne fait que consigner la décision.
Applier = Callable[[Session, uuid.UUID, AiAgentProposal, User], None]
_APPLIERS: dict[str, Applier] = {}


def register_applier(kind: str, applier: Applier) -> None:
    if kind in _APPLIERS:
        raise RuntimeError(f"nature de proposition déjà inscrite : {kind}")
    _APPLIERS[kind] = applier


@dataclass(frozen=True)
class Decision:
    proposal_id: uuid.UUID
    status: str
    # Vrai quand une première approbation attend encore la seconde personne.
    awaiting_second_approval: bool = False


def _locked(session: Session, tenant_id: uuid.UUID, proposal_id: uuid.UUID) -> AiAgentProposal:
    proposal = session.execute(
        select(AiAgentProposal)
        .where(AiAgentProposal.tenant_id == tenant_id, AiAgentProposal.id == proposal_id)
        .with_for_update()
    ).scalar_one_or_none()
    if proposal is None:
        raise NotFoundError("Proposition introuvable.")
    if proposal.status != ProposalStatus.PENDING:
        raise ConflictError("Cette proposition a déjà été traitée.")
    return proposal


def _check_user(session: Session, tenant_id: uuid.UUID, user: User, permission: str) -> None:
    role = resolve_role(session, user, tenant_id) if user.is_active else None
    if role is None or Permission(permission) not in permissions_for(role):
        raise ForbiddenError("Vous n'avez pas le droit de décider de cette proposition.")


def _close(
    session: Session, proposal: AiAgentProposal, status: str, user: User, now: datetime
) -> None:
    proposal.status = status
    proposal.decided_by_user_id = user.id
    proposal.decided_at = now
    proposal.updated_at = now
    session.flush()
    _finish_review_if_done(session, proposal, user, now)


def _finish_review_if_done(
    session: Session, proposal: AiAgentProposal, user: User, now: datetime
) -> None:
    pending = session.execute(
        select(func.count())
        .select_from(AiAgentProposal)
        .where(
            AiAgentProposal.tenant_id == proposal.tenant_id,
            AiAgentProposal.run_id == proposal.run_id,
            AiAgentProposal.status == ProposalStatus.PENDING,
        )
    ).scalar_one()
    run = session.get(AiAgentRun, proposal.run_id)
    if pending == 0 and run is not None and run.status == RunStatus.WAITING_REVIEW:
        runs.review_done(session, proposal.tenant_id, proposal.run_id, user.id, now)


def approve(
    session: Session, tenant_id: uuid.UUID, proposal_id: uuid.UUID, user: User, now: datetime
) -> Decision:
    proposal = _locked(session, tenant_id, proposal_id)
    _check_user(session, tenant_id, user, proposal.required_permission)
    resolver = _RESOLVERS.get(proposal.target_type)
    if resolver is None:
        # Aucun moyen de prouver que l'objet n'a pas changé : on refuse d'approuver.
        raise ConflictError("Type d'objet sans contrôle de version : approbation impossible.")
    current = resolver(session, tenant_id, proposal.target_id)
    if current is None or current != proposal.target_version:
        _close(session, proposal, ProposalStatus.STALE, user, now)
        return Decision(proposal.id, ProposalStatus.STALE)
    if proposal.approvals_required == 2 and proposal.first_approver_user_id is None:
        proposal.first_approver_user_id = user.id
        proposal.updated_at = now
        return Decision(proposal.id, ProposalStatus.PENDING, awaiting_second_approval=True)
    if proposal.first_approver_user_id == user.id and proposal.approvals_required == 2:
        raise ConflictError("La seconde approbation doit venir d'une autre personne.")
    applier = _APPLIERS.get(proposal.kind)
    if applier is not None:
        applier(session, tenant_id, proposal, user)
    _close(session, proposal, ProposalStatus.APPROVED, user, now)
    return Decision(proposal.id, ProposalStatus.APPROVED)


def reject(
    session: Session,
    tenant_id: uuid.UUID,
    proposal_id: uuid.UUID,
    user: User,
    now: datetime,
    *,
    reason: str | None = None,
) -> Decision:
    """Rejette la proposition ; `reason` (facultatif, déjà nettoyé par l'appelant) explique
    la décision dans l'écran et l'audit."""
    proposal = _locked(session, tenant_id, proposal_id)
    _check_user(session, tenant_id, user, proposal.required_permission)
    proposal.decision_reason = reason
    _close(session, proposal, ProposalStatus.REJECTED, user, now)
    return Decision(proposal.id, ProposalStatus.REJECTED)
