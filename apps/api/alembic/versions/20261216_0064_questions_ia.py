"""Assistant IA 7D : questions en langage naturel sur les chiffres du dossier.

`ai_questions` : une ligne par question (plan produit par l'IA, chiffres calculés par
Kora) ; le rôle applicatif lit, insère et met à jour, sans jamais supprimer. RLS forcée.

Révision : 0064
Parente  : 0063
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0064"
down_revision: str | None = "0063"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ai_questions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("plan", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("answer", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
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
            name=op.f("ck_ai_questions_status_valid"),
        ),
        sa.CheckConstraint(
            "(status = 'failed') = (error_code IS NOT NULL)",
            name=op.f("ck_ai_questions_error_iff_failed"),
        ),
        sa.CheckConstraint(
            "(status = 'succeeded') = (answer IS NOT NULL)",
            name=op.f("ck_ai_questions_answer_iff_succeeded"),
        ),
        sa.CheckConstraint(
            "char_length(question) BETWEEN 1 AND 500",
            name=op.f("ck_ai_questions_question_length"),
        ),
        sa.CheckConstraint(
            "(input_tokens IS NULL OR input_tokens >= 0) AND (output_tokens IS NULL OR output_tokens >= 0)",
            name=op.f("ck_ai_questions_tokens_positive"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["companies.id"],
            name=op.f("fk_ai_questions_tenant_id_companies"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["requested_by_user_id"],
            ["users.id"],
            name=op.f("fk_ai_questions_requested_by_user_id_users"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_questions")),
    )
    op.create_index(
        "ix_ai_questions_tenant_user_created",
        "ai_questions",
        ["tenant_id", "requested_by_user_id", "created_at"],
        unique=False,
    )

    op.execute("ALTER TABLE ai_questions ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE ai_questions FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON ai_questions "
        "USING (tenant_id = kora_current_tenant()) "
        "WITH CHECK (tenant_id = kora_current_tenant())"
    )
    op.execute("REVOKE ALL ON ai_questions FROM kora_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON ai_questions TO kora_app")


def downgrade() -> None:
    op.drop_index("ix_ai_questions_tenant_user_created", table_name="ai_questions")
    op.drop_table("ai_questions")
