"""Assistant IA 7E : revue commentée du dossier.

`ai_review_commentaries` : une ligne par demande de commentaire de la revue automatique
(constats figés au moment de la demande, commentaire de l'IA sans chiffre) ; le rôle
applicatif lit, insère et met à jour, sans jamais supprimer. RLS forcée.

Révision : 0065
Parente  : 0064
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0065"
down_revision: str | None = "0064"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ai_review_commentaries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("fiscal_year_id", sa.Uuid(), nullable=False),
        sa.Column("date_from", sa.Date(), nullable=False),
        sa.Column("date_to", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("review", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("commentary", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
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
            name=op.f("ck_ai_review_commentaries_status_valid"),
        ),
        sa.CheckConstraint(
            "(status = 'failed') = (error_code IS NOT NULL)",
            name=op.f("ck_ai_review_commentaries_error_iff_failed"),
        ),
        sa.CheckConstraint(
            "(status = 'succeeded') = (commentary IS NOT NULL)",
            name=op.f("ck_ai_review_commentaries_commentary_iff_succeeded"),
        ),
        sa.CheckConstraint(
            "date_from <= date_to",
            name=op.f("ck_ai_review_commentaries_period_valid"),
        ),
        sa.CheckConstraint(
            "(input_tokens IS NULL OR input_tokens >= 0) AND (output_tokens IS NULL OR output_tokens >= 0)",
            name=op.f("ck_ai_review_commentaries_tokens_positive"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["companies.id"],
            name=op.f("fk_ai_review_commentaries_tenant_id_companies"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "fiscal_year_id"],
            ["fiscal_years.tenant_id", "fiscal_years.id"],
            name=op.f("fk_ai_review_commentaries_tenant_id_fiscal_years"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["requested_by_user_id"],
            ["users.id"],
            name=op.f("fk_ai_review_commentaries_requested_by_user_id_users"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_review_commentaries")),
    )
    op.create_index(
        "ix_ai_review_commentaries_tenant_period",
        "ai_review_commentaries",
        ["tenant_id", "fiscal_year_id", "date_from", "date_to", "created_at"],
        unique=False,
    )

    op.execute("ALTER TABLE ai_review_commentaries ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE ai_review_commentaries FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON ai_review_commentaries "
        "USING (tenant_id = kora_current_tenant()) "
        "WITH CHECK (tenant_id = kora_current_tenant())"
    )
    op.execute("REVOKE ALL ON ai_review_commentaries FROM kora_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON ai_review_commentaries TO kora_app")


def downgrade() -> None:
    op.drop_index("ix_ai_review_commentaries_tenant_period", table_name="ai_review_commentaries")
    op.drop_table("ai_review_commentaries")
