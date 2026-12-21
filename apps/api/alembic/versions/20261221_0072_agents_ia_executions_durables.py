"""Exécutions durables des agents IA (A03).

Deux tables tenant sous RLS forcée :
- `ai_agent_runs` : état persistant de chaque exécution d'agent ; le rôle applicatif peut
  lire, créer et faire avancer une exécution, jamais la supprimer ;
- `ai_agent_run_events` : journal des transitions, en ajout seul (lecture et insertion).

Aucune exécution n'est créée par cette migration : l'orchestrateur reste désactivé tant
que `KORA_AI_AGENTS_ENABLED` n'est pas vrai.

Révision : 0072
Parente  : 0071
Créée le : 2026-12-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0072"
down_revision: str | None = "0071"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ai_agent_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("agent", sa.String(length=64), nullable=False),
        sa.Column("agent_version", sa.Integer(), nullable=False),
        sa.Column("subject_key", sa.String(length=160), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("policy_version", sa.String(length=32), nullable=False),
        sa.Column("model_digest", sa.String(length=128), nullable=True),
        sa.Column("input_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("requested_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("steps_used", sa.Integer(), nullable=False),
        sa.Column("max_steps", sa.Integer(), nullable=False),
        sa.Column("calls_used", sa.Integer(), nullable=False),
        sa.Column("max_calls", sa.Integer(), nullable=False),
        sa.Column("not_before", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("lease_owner", sa.String(length=128), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error_code", sa.String(length=64), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(status = 'RUNNING') = (lease_owner IS NOT NULL AND lease_expires_at IS NOT NULL)",
            name=op.f("ck_ai_agent_runs_lease_coherent"),
        ),
        sa.CheckConstraint(
            "(status IN ('SUCCEEDED', 'FAILED', 'CANCELLED')) = (finished_at IS NOT NULL)",
            name=op.f("ck_ai_agent_runs_finished_coherent"),
        ),
        sa.CheckConstraint(
            "status IN ('QUEUED', 'RUNNING', 'WAITING_REVIEW', 'SUCCEEDED', 'FAILED', 'CANCELLED')",
            name=op.f("ck_ai_agent_runs_status_valid"),
        ),
        sa.CheckConstraint(
            "attempts >= 0 AND max_attempts BETWEEN 1 AND 10 AND attempts <= max_attempts",
            name=op.f("ck_ai_agent_runs_attempts_bounded"),
        ),
        sa.CheckConstraint(
            "calls_used >= 0 AND max_calls BETWEEN 0 AND 20 AND calls_used <= max_calls",
            name=op.f("ck_ai_agent_runs_calls_bounded"),
        ),
        sa.CheckConstraint(
            "steps_used >= 0 AND max_steps BETWEEN 1 AND 20 AND steps_used <= max_steps",
            name=op.f("ck_ai_agent_runs_steps_bounded"),
        ),
        sa.ForeignKeyConstraint(
            ["requested_by_user_id"],
            ["users.id"],
            name=op.f("fk_ai_agent_runs_requested_by_user_id_users"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["companies.id"],
            name=op.f("fk_ai_agent_runs_tenant_id_companies"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_agent_runs")),
        sa.UniqueConstraint(
            "tenant_id",
            "agent",
            "agent_version",
            "subject_key",
            name=op.f("uq_ai_agent_runs_tenant_id_agent_agent_version_subject_key"),
        ),
        sa.UniqueConstraint("tenant_id", "id", name=op.f("uq_ai_agent_runs_tenant_id_id")),
    )
    op.create_index(
        "ix_ai_agent_runs_due", "ai_agent_runs", ["tenant_id", "status", "not_before"], unique=False
    )
    op.create_table(
        "ai_agent_run_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("from_status", sa.String(length=16), nullable=True),
        sa.Column("to_status", sa.String(length=16), nullable=False),
        sa.Column("actor", sa.String(length=128), nullable=False),
        sa.Column("detail", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "run_id"],
            ["ai_agent_runs.tenant_id", "ai_agent_runs.id"],
            name=op.f("fk_ai_agent_run_events_tenant_id_ai_agent_runs"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["companies.id"],
            name=op.f("fk_ai_agent_run_events_tenant_id_companies"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_agent_run_events")),
    )
    op.create_index(
        "ix_ai_agent_run_events_run",
        "ai_agent_run_events",
        ["tenant_id", "run_id", "id"],
        unique=False,
    )
    for table in ("ai_agent_runs", "ai_agent_run_events"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} "
            "USING (tenant_id = kora_current_tenant()) "
            "WITH CHECK (tenant_id = kora_current_tenant())"
        )
        op.execute(f"REVOKE ALL ON {table} FROM kora_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON ai_agent_runs TO kora_app")
    op.execute("GRANT SELECT, INSERT ON ai_agent_run_events TO kora_app")


def downgrade() -> None:
    op.drop_index("ix_ai_agent_run_events_run", table_name="ai_agent_run_events")
    op.drop_table("ai_agent_run_events")
    op.drop_index("ix_ai_agent_runs_due", table_name="ai_agent_runs")
    op.drop_table("ai_agent_runs")
