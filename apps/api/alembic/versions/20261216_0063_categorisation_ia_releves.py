"""Assistant IA 7C : contreparties proposées par l'IA pour les lignes d'un relevé.

`ai_statement_categorizations` : une ligne par relevé (clé étrangère composite vers
le relevé du même dossier, cascade) ; le rôle applicatif lit, insère et met à jour,
sans jamais supprimer. RLS forcée.

Révision : 0063
Parente  : 0062
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0063"
down_revision: str | None = "0062"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ai_statement_categorizations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("statement_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("proposals", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("lines_sent", sa.Integer(), nullable=True),
        sa.Column("error_code", sa.String(length=40), nullable=True),
        sa.Column("model", sa.String(length=64), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("requested_by_user_id", sa.Uuid(), nullable=False),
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
            name=op.f("ck_ai_statement_categorizations_status_valid"),
        ),
        sa.CheckConstraint(
            "(status = 'failed') = (error_code IS NOT NULL)",
            name=op.f("ck_ai_statement_categorizations_error_iff_failed"),
        ),
        sa.CheckConstraint(
            "(input_tokens IS NULL OR input_tokens >= 0) AND (output_tokens IS NULL OR output_tokens >= 0) AND (lines_sent IS NULL OR lines_sent >= 0)",
            name=op.f("ck_ai_statement_categorizations_counts_positive"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "statement_id"],
            ["bank_statements.tenant_id", "bank_statements.id"],
            name=op.f("fk_ai_statement_categorizations_tenant_id_bank_statements"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["companies.id"],
            name=op.f("fk_ai_statement_categorizations_tenant_id_companies"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["requested_by_user_id"],
            ["users.id"],
            name=op.f("fk_ai_statement_categorizations_requested_by_user_id_users"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_statement_categorizations")),
        sa.UniqueConstraint(
            "tenant_id",
            "statement_id",
            name=op.f("uq_ai_statement_categorizations_tenant_id_statement_id"),
        ),
    )

    op.execute("ALTER TABLE ai_statement_categorizations ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE ai_statement_categorizations FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON ai_statement_categorizations "
        "USING (tenant_id = kora_current_tenant()) "
        "WITH CHECK (tenant_id = kora_current_tenant())"
    )
    op.execute("REVOKE ALL ON ai_statement_categorizations FROM kora_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON ai_statement_categorizations TO kora_app")


def downgrade() -> None:
    op.drop_table("ai_statement_categorizations")
