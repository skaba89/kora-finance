"""Exécutions durables des agents IA (A03).

Une exécution est l'unité de travail d'un agent sur un objet ou un événement du dossier
(pièce déposée, relevé importé…). Son état est persisté en base, sous RLS, et non dans
la file Redis : un worker qui meurt, un Redis vidé ou un message enfilé deux fois ne
perd ni ne double une exécution.

- unicité (dossier, agent, version, objet) : un même événement ne crée qu'une exécution ;
- bail (`lease_*`) prolongé par battement : un worker mort laisse expirer son bail et
  l'exécution est reprise, jamais exécutée en parallèle par deux workers ;
- version de politique et empreinte du modèle figées à la création ;
- journal des transitions en ajout seul (`ai_agent_run_events`) ;
- propositions des outils « brouillon » (`ai_agent_proposals`), appliquées seulement
  après approbation humaine.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from kora.db.base import Base
from kora.models.common import created_at_column, updated_at_column, uuid_pk


class RunStatus:
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    WAITING_REVIEW = "WAITING_REVIEW"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


TERMINAL = frozenset({RunStatus.SUCCEEDED, RunStatus.FAILED, RunStatus.CANCELLED})
ALL_STATUSES = (
    RunStatus.QUEUED,
    RunStatus.RUNNING,
    RunStatus.WAITING_REVIEW,
    RunStatus.SUCCEEDED,
    RunStatus.FAILED,
    RunStatus.CANCELLED,
)


class AiAgentRun(Base):
    """Exécution d'un agent IA sur un objet du dossier : état persistant, bail du worker,
    réessais bornés, budgets consommés, politique et modèle figés à la création."""

    __tablename__ = "ai_agent_runs"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    agent: Mapped[str] = mapped_column(String(64))
    agent_version: Mapped[int] = mapped_column(Integer)
    # Objet ou événement traité, par exemple « attachment:<uuid> » : clé d'unicité.
    subject_key: Mapped[str] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(16))
    policy_version: Mapped[str] = mapped_column(String(32))
    model_digest: Mapped[str | None] = mapped_column(String(128))
    # Entrée minimale (identifiants, jamais de contenu ni de montant hors besoin).
    input_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)
    requested_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    attempts: Mapped[int] = mapped_column(Integer)
    max_attempts: Mapped[int] = mapped_column(Integer)
    steps_used: Mapped[int] = mapped_column(Integer)
    max_steps: Mapped[int] = mapped_column(Integer)
    calls_used: Mapped[int] = mapped_column(Integer)
    max_calls: Mapped[int] = mapped_column(Integer)
    not_before: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    deadline_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    lease_owner: Mapped[str | None] = mapped_column(String(128))
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error_code: Mapped[str | None] = mapped_column(String(64))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()

    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        UniqueConstraint("tenant_id", "agent", "agent_version", "subject_key"),
        CheckConstraint(
            "status IN ('QUEUED', 'RUNNING', 'WAITING_REVIEW', 'SUCCEEDED', 'FAILED', 'CANCELLED')",
            name="status_valid",
        ),
        CheckConstraint(
            "attempts >= 0 AND max_attempts BETWEEN 1 AND 10 AND attempts <= max_attempts",
            name="attempts_bounded",
        ),
        CheckConstraint(
            "steps_used >= 0 AND max_steps BETWEEN 1 AND 20 AND steps_used <= max_steps",
            name="steps_bounded",
        ),
        CheckConstraint(
            "calls_used >= 0 AND max_calls BETWEEN 0 AND 20 AND calls_used <= max_calls",
            name="calls_bounded",
        ),
        # Un bail n'existe que pendant l'exécution, et toujours complet.
        CheckConstraint(
            "(status = 'RUNNING') = (lease_owner IS NOT NULL AND lease_expires_at IS NOT NULL)",
            name="lease_coherent",
        ),
        CheckConstraint(
            "(status IN ('SUCCEEDED', 'FAILED', 'CANCELLED')) = (finished_at IS NOT NULL)",
            name="finished_coherent",
        ),
        Index("ix_ai_agent_runs_due", "tenant_id", "status", "not_before"),
    )


class AiAgentRunEvent(Base):
    """Journal des transitions d'une exécution d'agent, en ajout seul (droits PostgreSQL) :
    qui a fait passer l'exécution d'un état à l'autre, quand et pourquoi. L'identifiant
    croissant donne l'ordre exact des transitions, même dans une seule transaction."""

    __tablename__ = "ai_agent_run_events"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    run_id: Mapped[uuid.UUID]
    kind: Mapped[str] = mapped_column(String(32))
    from_status: Mapped[str | None] = mapped_column(String(16))
    to_status: Mapped[str] = mapped_column(String(16))
    actor: Mapped[str] = mapped_column(String(128))
    detail: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "run_id"],
            ["ai_agent_runs.tenant_id", "ai_agent_runs.id"],
            ondelete="CASCADE",
        ),
        Index("ix_ai_agent_run_events_run", "tenant_id", "run_id", "id"),
    )


class ProposalStatus:
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    # L'objet visé a changé depuis la proposition : elle ne peut plus être approuvée.
    STALE = "STALE"


class AiAgentProposal(Base):
    """Proposition écrite par un outil « brouillon » d'agent (A03b), séparée des objets
    métier : rien n'est appliqué tant qu'une personne habilitée ne l'a pas approuvée, et
    l'approbation est refusée si l'objet visé a changé depuis (version figée).

    `idempotency_key` (empreinte exécution + outil + arguments) : rejouer le même appel
    d'outil ne crée pas une seconde proposition. Double contrôle : avec
    `approvals_required = 2`, deux personnes distinctes doivent approuver."""

    __tablename__ = "ai_agent_proposals"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    run_id: Mapped[uuid.UUID]
    tool: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(64))
    target_type: Mapped[str] = mapped_column(String(64))
    target_id: Mapped[uuid.UUID | None]
    # Version de l'objet visé lue au moment de la proposition (contrôle de péremption).
    target_version: Mapped[str | None] = mapped_column(String(64))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    idempotency_key: Mapped[str] = mapped_column(String(64))
    # Permission exigée de chaque approbateur (valeur de `Permission`).
    required_permission: Mapped[str] = mapped_column(String(64))
    approvals_required: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16))
    first_approver_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    decided_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Motif facultatif d'un rejet (A10b, migration 0074) : 1 à 500 caractères.
    decision_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()

    __table_args__ = (
        CheckConstraint(
            "decision_reason IS NULL OR status = 'REJECTED'", name="reason_only_rejected"
        ),
        CheckConstraint(
            "decision_reason IS NULL OR char_length(btrim(decision_reason)) BETWEEN 1 AND 500",
            name="reason_length",
        ),
        UniqueConstraint("tenant_id", "idempotency_key"),
        ForeignKeyConstraint(
            ["tenant_id", "run_id"],
            ["ai_agent_runs.tenant_id", "ai_agent_runs.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "status IN ('PENDING', 'APPROVED', 'REJECTED', 'STALE')", name="status_valid"
        ),
        CheckConstraint("approvals_required BETWEEN 1 AND 2", name="approvals_bounded"),
        CheckConstraint("(status = 'PENDING') = (decided_at IS NULL)", name="decided_coherent"),
        # Le second approbateur est toujours une autre personne que le premier.
        CheckConstraint(
            "first_approver_user_id IS NULL OR decided_by_user_id IS NULL"
            " OR status <> 'APPROVED' OR approvals_required = 1"
            " OR first_approver_user_id <> decided_by_user_id",
            name="four_eyes",
        ),
        Index("ix_ai_agent_proposals_run", "tenant_id", "run_id"),
        Index("ix_ai_agent_proposals_pending", "tenant_id", "status"),
    )


class AiAgentPause(Base):
    """Agent mis en pause pour un dossier (A10b) : tant que la ligne existe, aucune
    exécution de cet agent n'est créée ni lancée pour le dossier. La reprise supprime la
    ligne ; l'historique est dans le journal d'audit."""

    __tablename__ = "ai_agent_pauses"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    agent: Mapped[str] = mapped_column(String(64))
    paused_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (UniqueConstraint("tenant_id", "agent"),)
