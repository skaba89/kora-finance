"""Propositions des outils « brouillon » des agents IA (A03b).

`ai_agent_proposals`, table tenant sous RLS forcée : ce qu'un agent propose (écriture,
catégorisation…) y reste, séparé des objets métier, jusqu'à la décision d'une personne
habilitée. Le rôle applicatif lit, crée et décide ; il ne supprime jamais.

Révision : 0073
Parente  : 0072
Créée le : 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0073"
down_revision: str | None = "0072"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ai_agent_proposals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("tool", sa.String(length=64), nullable=False),
        sa.Column("kind", sa.String(length=64), nullable=False),
        sa.Column("target_type", sa.String(length=64), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=True),
        sa.Column("target_version", sa.String(length=64), nullable=True),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("idempotency_key", sa.String(length=64), nullable=False),
        sa.Column("required_permission", sa.String(length=64), nullable=False),
        sa.Column("approvals_required", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("first_approver_user_id", sa.Uuid(), nullable=True),
        sa.Column("decided_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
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
            "(status = 'PENDING') = (decided_at IS NULL)",
            name=op.f("ck_ai_agent_proposals_decided_coherent"),
        ),
        sa.CheckConstraint(
            "first_approver_user_id IS NULL OR decided_by_user_id IS NULL OR status <> 'APPROVED' OR approvals_required = 1 OR first_approver_user_id <> decided_by_user_id",
            name=op.f("ck_ai_agent_proposals_four_eyes"),
        ),
        sa.CheckConstraint(
            "status IN ('PENDING', 'APPROVED', 'REJECTED', 'STALE')",
            name=op.f("ck_ai_agent_proposals_status_valid"),
        ),
        sa.CheckConstraint(
            "approvals_required BETWEEN 1 AND 2",
            name=op.f("ck_ai_agent_proposals_approvals_bounded"),
        ),
        sa.ForeignKeyConstraint(
            ["decided_by_user_id"],
            ["users.id"],
            name=op.f("fk_ai_agent_proposals_decided_by_user_id_users"),
        ),
        sa.ForeignKeyConstraint(
            ["first_approver_user_id"],
            ["users.id"],
            name=op.f("fk_ai_agent_proposals_first_approver_user_id_users"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "run_id"],
            ["ai_agent_runs.tenant_id", "ai_agent_runs.id"],
            name=op.f("fk_ai_agent_proposals_tenant_id_ai_agent_runs"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["companies.id"],
            name=op.f("fk_ai_agent_proposals_tenant_id_companies"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_agent_proposals")),
        sa.UniqueConstraint(
            "tenant_id",
            "idempotency_key",
            name=op.f("uq_ai_agent_proposals_tenant_id_idempotency_key"),
        ),
    )
    op.create_index(
        "ix_ai_agent_proposals_pending", "ai_agent_proposals", ["tenant_id", "status"], unique=False
    )
    op.create_index(
        "ix_ai_agent_proposals_run", "ai_agent_proposals", ["tenant_id", "run_id"], unique=False
    )
    op.execute("ALTER TABLE ai_agent_proposals ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE ai_agent_proposals FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON ai_agent_proposals "
        "USING (tenant_id = kora_current_tenant()) "
        "WITH CHECK (tenant_id = kora_current_tenant())"
    )
    op.execute("REVOKE ALL ON ai_agent_proposals FROM kora_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON ai_agent_proposals TO kora_app")


def downgrade() -> None:
    op.drop_index("ix_ai_agent_proposals_run", table_name="ai_agent_proposals")
    op.drop_index("ix_ai_agent_proposals_pending", table_name="ai_agent_proposals")
    op.drop_table("ai_agent_proposals")
