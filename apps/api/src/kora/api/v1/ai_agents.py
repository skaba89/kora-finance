"""Agents IA : suivi des exécutions et revue humaine des propositions (A03c).

Lecture : exécutions, journal, propositions (file d'exception : échecs et propositions
en attente). Décision : approuver ou rejeter une proposition — la permission exigée est
celle que porte la proposition, revérifiée par le service ; approuver n'applique rien.
Annuler une exécution rejette ses propositions en attente.

Les champs `payload` et `detail` viennent d'un agent : ce sont des données à afficher
comme du texte, jamais du code ni des instructions."""

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Path
from pydantic import BaseModel, ConfigDict, Field

from kora.ai.agents import pauses, review, status
from kora.api.v1.common import TENANT_ERRORS, WRITE_ERRORS, Limit, Offset, Page
from kora.auth.deps import Ctx, DbSession
from kora.models.agents import AiAgentProposal, AiAgentRun, AiAgentRunEvent
from kora.models.common import utcnow
from kora.tenancy.deps import EntriesRead, EntriesWrite

router = APIRouter(prefix="/companies/{company_id}", tags=["assistant IA"])

RunStatusValue = Literal["QUEUED", "RUNNING", "WAITING_REVIEW", "SUCCEEDED", "FAILED", "CANCELLED"]
ProposalStatusValue = Literal["PENDING", "APPROVED", "REJECTED", "STALE"]


def _entry_id(snapshot: dict[str, object]) -> uuid.UUID | None:
    """Identifiant d'écriture de l'instantané, s'il est bien formé (jamais d'erreur)."""
    value = snapshot.get("entry_id")
    if not isinstance(value, str):
        return None
    try:
        return uuid.UUID(value)
    except ValueError:
        return None


class AgentRunOut(BaseModel):
    id: uuid.UUID
    agent: str
    agent_version: int
    subject_key: str
    status: RunStatusValue
    attempts: int
    max_attempts: int
    steps_used: int
    max_steps: int
    calls_used: int
    max_calls: int
    last_error_code: str | None
    requested_by_user_id: uuid.UUID | None
    pending_proposals: int = Field(description="Propositions qui attendent une décision")
    entry_id: uuid.UUID | None = Field(
        default=None,
        description="Écriture liée à l'exécution (pièce d'une écriture), s'il y en a une",
    )
    created_at: str
    finished_at: str | None

    @classmethod
    def of(cls, run: AiAgentRun, pending: int) -> "AgentRunOut":
        return cls(
            id=run.id,
            agent=run.agent,
            agent_version=run.agent_version,
            subject_key=run.subject_key,
            status=run.status,
            attempts=run.attempts,
            max_attempts=run.max_attempts,
            steps_used=run.steps_used,
            max_steps=run.max_steps,
            calls_used=run.calls_used,
            max_calls=run.max_calls,
            last_error_code=run.last_error_code,
            requested_by_user_id=run.requested_by_user_id,
            pending_proposals=pending,
            entry_id=_entry_id(run.input_snapshot),
            created_at=run.created_at.isoformat(),
            finished_at=run.finished_at.isoformat() if run.finished_at else None,
        )


class AgentRunEventOut(BaseModel):
    kind: str
    from_status: str | None
    to_status: str
    actor: str
    detail: dict[str, Any] = Field(description="Codes et empreintes, jamais d'arguments")
    created_at: str

    @classmethod
    def of(cls, event: AiAgentRunEvent) -> "AgentRunEventOut":
        return cls(
            kind=event.kind,
            from_status=event.from_status,
            to_status=event.to_status,
            actor=event.actor,
            detail=event.detail,
            created_at=event.created_at.isoformat(),
        )


class AgentProposalOut(BaseModel):
    id: uuid.UUID
    run_id: uuid.UUID
    tool: str
    kind: str
    target_type: str
    target_id: uuid.UUID | None
    payload: dict[str, Any] = Field(description="Proposition de l'agent : donnée non fiable")
    required_permission: str
    approvals_required: int
    status: ProposalStatusValue
    first_approver_user_id: uuid.UUID | None
    decided_by_user_id: uuid.UUID | None
    decided_at: str | None
    decision_reason: str | None = Field(description="Motif saisi lors d'un rejet (facultatif)")
    created_at: str

    @classmethod
    def of(cls, proposal: AiAgentProposal) -> "AgentProposalOut":
        return cls(
            id=proposal.id,
            run_id=proposal.run_id,
            tool=proposal.tool,
            kind=proposal.kind,
            target_type=proposal.target_type,
            target_id=proposal.target_id,
            payload=proposal.payload,
            required_permission=proposal.required_permission,
            approvals_required=proposal.approvals_required,
            status=proposal.status,
            first_approver_user_id=proposal.first_approver_user_id,
            decided_by_user_id=proposal.decided_by_user_id,
            decided_at=proposal.decided_at.isoformat() if proposal.decided_at else None,
            decision_reason=proposal.decision_reason,
            created_at=proposal.created_at.isoformat(),
        )


class AgentRejectIn(BaseModel):
    """Corps facultatif d'un rejet : un motif court, espaces de tête et de fin retirés ;
    vide = sans motif."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    reason: str | None = Field(default=None, max_length=500)


class AgentRunDetailOut(BaseModel):
    run: AgentRunOut
    events: list[AgentRunEventOut]
    proposals: list[AgentProposalOut]

    @classmethod
    def of(cls, detail: review.RunDetail) -> "AgentRunDetailOut":
        pending = sum(1 for p in detail.proposals if p.status == "PENDING")
        return cls(
            run=AgentRunOut.of(detail.run, pending),
            events=[AgentRunEventOut.of(e) for e in detail.events],
            proposals=[AgentProposalOut.of(p) for p in detail.proposals],
        )


class AgentDecisionOut(BaseModel):
    proposal: AgentProposalOut
    awaiting_second_approval: bool = Field(
        description="Première approbation enregistrée : une autre personne doit approuver"
    )


@router.get("/ai/agent-runs", responses=TENANT_ERRORS)
def list_agent_runs(
    tenant: EntriesRead,
    db: DbSession,
    limit: Limit = 50,
    offset: Offset = 0,
    status: RunStatusValue | None = None,
) -> Page[AgentRunOut]:
    """Exécutions des agents du dossier, les plus récentes d'abord."""
    rows, total = review.list_runs(db, tenant.company_id, status, limit, offset)
    return Page[AgentRunOut](
        items=[AgentRunOut.of(run, pending) for run, pending in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/ai/agent-runs/{run_id}", responses=TENANT_ERRORS)
def get_agent_run(run_id: uuid.UUID, tenant: EntriesRead, db: DbSession) -> AgentRunDetailOut:
    """Une exécution, son journal complet et ses propositions."""
    return AgentRunDetailOut.of(review.get_run(db, tenant.company_id, run_id))


@router.post("/ai/agent-runs/{run_id}/cancel", responses=WRITE_ERRORS)
def cancel_agent_run(
    run_id: uuid.UUID, tenant: EntriesWrite, db: DbSession, ctx: Ctx
) -> AgentRunDetailOut:
    """Annule une exécution non terminée ; ses propositions en attente sont rejetées."""
    detail = review.cancel_run(
        db, tenant.company_id, run_id, tenant.user, utcnow(), ip_address=ctx.ip_address
    )
    return AgentRunDetailOut.of(detail)


class AgentStateOut(BaseModel):
    agent: str = Field(description="Nom technique de l'agent (ex. `recouvrement.priorites`)")
    paused: bool = Field(description="En pause pour ce dossier : aucune exécution ne part")
    paused_at: str | None
    paused_by_user_id: uuid.UUID | None

    @classmethod
    def of(cls, state: pauses.AgentState) -> "AgentStateOut":
        return cls(
            agent=state.agent,
            paused=state.paused,
            paused_at=state.paused_at.isoformat() if state.paused_at else None,
            paused_by_user_id=state.paused_by_user_id,
        )


AgentName = Annotated[str, Path(max_length=64, pattern=r"^[a-z0-9_]+(\.[a-z0-9_]+)*$")]


class AgentFailureOut(BaseModel):
    agent: str
    code: str | None = Field(description="Code d'erreur de l'exécution (jamais de message)")
    finished_at: str


class AgentsStatusOut(BaseModel):
    agents_enabled: bool = Field(description="Coupe-circuit global KORA_AI_AGENTS_ENABLED")
    module_enabled: bool = Field(description="Module « Assistant IA » actif pour le dossier")
    window_start_hour: int
    window_end_hour: int
    window_open: bool = Field(description="Plage horaire des agents ouverte maintenant (UTC)")
    runs_today: int = Field(description="Exécutions créées depuis minuit UTC pour ce dossier")
    daily_limit: int
    failures_7d: int
    recent_failures: list[AgentFailureOut]
    engine: Literal["disabled", "claude", "dsig"]
    engine_ready: bool = Field(description="Moteur configuré (clé présente)")
    gateway: Literal["not_applicable", "ready", "not_ready", "unreachable"] = Field(
        description="Passerelle DSIG (mode dsig) : réponse de GET /readyz, 3 s au plus"
    )
    degraded: bool = Field(description="Moteur choisi mais indisponible : à afficher")

    @classmethod
    def of(cls, state: status.AgentsStatus) -> "AgentsStatusOut":
        return cls(
            agents_enabled=state.agents_enabled,
            module_enabled=state.module_enabled,
            window_start_hour=state.window_start_hour,
            window_end_hour=state.window_end_hour,
            window_open=state.window_open,
            runs_today=state.runs_today,
            daily_limit=state.daily_limit,
            failures_7d=state.failures_7d,
            recent_failures=[
                AgentFailureOut(agent=f.agent, code=f.code, finished_at=f.finished_at.isoformat())
                for f in state.recent_failures
            ],
            engine=state.engine,
            engine_ready=state.engine_ready,
            gateway=state.gateway,
            degraded=state.degraded,
        )


@router.get("/ai/agents/status", responses=TENANT_ERRORS)
def agents_status(tenant: EntriesRead, db: DbSession) -> AgentsStatusOut:
    """État des agents du dossier : orchestrateur, quota du jour, échecs sur 7 jours et
    disponibilité du moteur (statut dégradé explicite si la passerelle ne répond pas)."""
    return AgentsStatusOut.of(status.compute(db, tenant.company_id, utcnow()))


@router.get("/ai/agents", responses=TENANT_ERRORS)
def list_agents(tenant: EntriesRead, db: DbSession) -> list[AgentStateOut]:
    """Agents disponibles et leur pause éventuelle pour ce dossier."""
    return [AgentStateOut.of(s) for s in pauses.states(db, tenant.company_id)]


def _pause(
    agent: str, tenant: EntriesWrite, db: DbSession, ctx: Ctx, *, paused: bool
) -> AgentStateOut:
    state = pauses.set_paused(
        db,
        tenant.company_id,
        agent,
        tenant.user,
        utcnow(),
        paused=paused,
        ip_address=ctx.ip_address,
    )
    return AgentStateOut.of(state)


@router.post("/ai/agents/{agent}/pause", responses=WRITE_ERRORS)
def pause_agent(agent: AgentName, tenant: EntriesWrite, db: DbSession, ctx: Ctx) -> AgentStateOut:
    """Met l'agent en pause pour ce dossier (même droit que l'annulation d'une exécution) :
    plus aucune exécution n'est créée, celles en file sont annulées. Idempotent, audité."""
    return _pause(agent, tenant, db, ctx, paused=True)


@router.post("/ai/agents/{agent}/resume", responses=WRITE_ERRORS)
def resume_agent(agent: AgentName, tenant: EntriesWrite, db: DbSession, ctx: Ctx) -> AgentStateOut:
    """Reprend l'agent pour ce dossier. Idempotent, audité."""
    return _pause(agent, tenant, db, ctx, paused=False)


@router.get("/ai/agent-proposals", responses=TENANT_ERRORS)
def list_agent_proposals(
    tenant: EntriesRead,
    db: DbSession,
    limit: Limit = 50,
    offset: Offset = 0,
    status: ProposalStatusValue | None = None,
) -> Page[AgentProposalOut]:
    """Propositions des agents, les plus récentes d'abord (`status=PENDING` : à décider)."""
    rows, total = review.list_proposals(db, tenant.company_id, status, limit, offset)
    return Page[AgentProposalOut](
        items=[AgentProposalOut.of(p) for p in rows], total=total, limit=limit, offset=offset
    )


def _decide(
    proposal_id: uuid.UUID,
    tenant: EntriesRead,
    db: DbSession,
    ctx: Ctx,
    *,
    approve: bool,
    reason: str | None = None,
) -> AgentDecisionOut:
    decision, proposal = review.decide(
        db,
        tenant.company_id,
        proposal_id,
        tenant.user,
        utcnow(),
        approve=approve,
        ip_address=ctx.ip_address,
        reason=reason,
    )
    return AgentDecisionOut(
        proposal=AgentProposalOut.of(proposal),
        awaiting_second_approval=decision.awaiting_second_approval,
    )


@router.post("/ai/agent-proposals/{proposal_id}/approve", responses=WRITE_ERRORS)
def approve_agent_proposal(
    proposal_id: uuid.UUID, tenant: EntriesRead, db: DbSession, ctx: Ctx
) -> AgentDecisionOut:
    """Approuve une proposition (permission exigée par la proposition, objet inchangé,
    double contrôle par deux personnes si demandé). N'applique rien par elle-même."""
    return _decide(proposal_id, tenant, db, ctx, approve=True)


@router.post("/ai/agent-proposals/{proposal_id}/reject", responses=WRITE_ERRORS)
def reject_agent_proposal(
    proposal_id: uuid.UUID,
    tenant: EntriesRead,
    db: DbSession,
    ctx: Ctx,
    body: AgentRejectIn | None = None,
) -> AgentDecisionOut:
    """Rejette une proposition (même permission que pour l'approuver), avec un motif
    facultatif de 500 caractères au plus, conservé et journalisé."""
    reason = body.reason if body is not None and body.reason else None
    return _decide(proposal_id, tenant, db, ctx, approve=False, reason=reason)
