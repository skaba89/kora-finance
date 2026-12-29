"""Assistant IA 7H : facture ou devis depuis une phrase.

`ai_sales_drafts` : une ligne par phrase décrivant une facture ou un devis ; `result`
contient le brouillon de vente proposé, contrôlé par Kora. Le brouillon n'est créé que
sur un clic de la personne (`applied_at`, une seule fois ; `document_id` = référence du
brouillon créé, sans clé étrangère : un brouillon de vente reste supprimable). Le rôle
applicatif lit, insère et met à jour, sans jamais supprimer. RLS forcée.

Révision : 0078
Parente  : 0077
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0078"
down_revision: str | None = "0077"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ai_sales_drafts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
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
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("applied_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("document_id", sa.Uuid(), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'succeeded', 'failed')",
            name=op.f("ck_ai_sales_drafts_status_valid"),
        ),
        sa.CheckConstraint(
            "(status = 'failed') = (error_code IS NOT NULL)",
            name=op.f("ck_ai_sales_drafts_error_iff_failed"),
        ),
        sa.CheckConstraint(
            "(status = 'succeeded') = (result IS NOT NULL)",
            name=op.f("ck_ai_sales_drafts_result_iff_succeeded"),
        ),
        sa.CheckConstraint(
            "char_length(text) BETWEEN 1 AND 500",
            name=op.f("ck_ai_sales_drafts_text_length"),
        ),
        sa.CheckConstraint(
            "(input_tokens IS NULL OR input_tokens >= 0) AND (output_tokens IS NULL OR output_tokens >= 0)",
            name=op.f("ck_ai_sales_drafts_tokens_positive"),
        ),
        sa.CheckConstraint(
            "(applied_at IS NULL) = (applied_by_user_id IS NULL)",
            name=op.f("ck_ai_sales_drafts_applied_consistent"),
        ),
        sa.CheckConstraint(
            "applied_at IS NULL OR status = 'succeeded'",
            name=op.f("ck_ai_sales_drafts_applied_if_succeeded"),
        ),
        sa.CheckConstraint(
            "document_id IS NULL OR applied_at IS NOT NULL",
            name=op.f("ck_ai_sales_drafts_document_if_applied"),
        ),
        sa.ForeignKeyConstraint(
            ["applied_by_user_id"],
            ["users.id"],
            name=op.f("fk_ai_sales_drafts_applied_by_user_id_users"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["companies.id"],
            name=op.f("fk_ai_sales_drafts_tenant_id_companies"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["requested_by_user_id"],
            ["users.id"],
            name=op.f("fk_ai_sales_drafts_requested_by_user_id_users"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_sales_drafts")),
    )
    op.create_index(
        "ix_ai_sales_drafts_tenant_user_created",
        "ai_sales_drafts",
        ["tenant_id", "requested_by_user_id", "created_at"],
        unique=False,
    )

    op.execute("ALTER TABLE ai_sales_drafts ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE ai_sales_drafts FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON ai_sales_drafts "
        "USING (tenant_id = kora_current_tenant()) "
        "WITH CHECK (tenant_id = kora_current_tenant())"
    )
    op.execute("REVOKE ALL ON ai_sales_drafts FROM kora_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON ai_sales_drafts TO kora_app")


def downgrade() -> None:
    op.drop_index("ix_ai_sales_drafts_tenant_user_created", table_name="ai_sales_drafts")
    op.drop_table("ai_sales_drafts")
