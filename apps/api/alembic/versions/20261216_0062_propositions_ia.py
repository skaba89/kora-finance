"""Assistant IA 7B : propositions d'écriture rédigées par l'IA (table tenant, RLS forcée).

`ai_proposals` : une ligne par pièce (clé étrangère composite vers la pièce du même
dossier) ; le rôle applicatif lit, insère et met à jour (relance, application par
une personne), sans jamais supprimer — la ligne disparaît avec sa pièce (cascade).

Révision : 0062
Parente  : 0061
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0062"
down_revision: str | None = "0061"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ai_proposals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("attachment_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("proposal", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("error_code", sa.String(length=40), nullable=True),
        sa.Column("model", sa.String(length=64), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("requested_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("applied_by_user_id", sa.Uuid(), nullable=True),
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
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'succeeded', 'failed')",
            name=op.f("ck_ai_proposals_status_valid"),
        ),
        sa.CheckConstraint(
            "(status = 'failed') = (error_code IS NOT NULL)",
            name=op.f("ck_ai_proposals_error_iff_failed"),
        ),
        sa.CheckConstraint(
            "(input_tokens IS NULL OR input_tokens >= 0) AND (output_tokens IS NULL OR output_tokens >= 0)",
            name=op.f("ck_ai_proposals_tokens_positive"),
        ),
        sa.CheckConstraint(
            "(applied_at IS NULL) = (applied_by_user_id IS NULL)",
            name=op.f("ck_ai_proposals_applied_consistent"),
        ),
        sa.CheckConstraint(
            "applied_at IS NULL OR status = 'succeeded'",
            name=op.f("ck_ai_proposals_applied_if_succeeded"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "attachment_id"],
            ["attachments.tenant_id", "attachments.id"],
            name=op.f("fk_ai_proposals_tenant_id_attachments"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["companies.id"],
            name=op.f("fk_ai_proposals_tenant_id_companies"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["requested_by_user_id"],
            ["users.id"],
            name=op.f("fk_ai_proposals_requested_by_user_id_users"),
        ),
        sa.ForeignKeyConstraint(
            ["applied_by_user_id"],
            ["users.id"],
            name=op.f("fk_ai_proposals_applied_by_user_id_users"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_proposals")),
        sa.UniqueConstraint(
            "tenant_id",
            "attachment_id",
            name=op.f("uq_ai_proposals_tenant_id_attachment_id"),
        ),
    )

    op.execute("ALTER TABLE ai_proposals ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE ai_proposals FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON ai_proposals "
        "USING (tenant_id = kora_current_tenant()) "
        "WITH CHECK (tenant_id = kora_current_tenant())"
    )
    op.execute("REVOKE ALL ON ai_proposals FROM kora_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON ai_proposals TO kora_app")


def downgrade() -> None:
    op.drop_table("ai_proposals")
