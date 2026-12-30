"""Assistant IA 7I : fiche tiers depuis un texte collé.

`ai_partner_drafts` : une ligne par texte collé (signature d'e-mail, en-tête de
facture, carte de visite) ; `result` contient la fiche proposée, contrôlée par Kora, et
les doublons possibles. La fiche n'est créée que par le formulaire habituel. Le rôle
applicatif lit, insère et met à jour, sans jamais supprimer. RLS forcée.

Révision : 0079
Parente  : 0078
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0079"
down_revision: str | None = "0078"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ai_partner_drafts",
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
        sa.CheckConstraint(
            "status IN ('pending', 'succeeded', 'failed')",
            name=op.f("ck_ai_partner_drafts_status_valid"),
        ),
        sa.CheckConstraint(
            "(status = 'failed') = (error_code IS NOT NULL)",
            name=op.f("ck_ai_partner_drafts_error_iff_failed"),
        ),
        sa.CheckConstraint(
            "(status = 'succeeded') = (result IS NOT NULL)",
            name=op.f("ck_ai_partner_drafts_result_iff_succeeded"),
        ),
        sa.CheckConstraint(
            "char_length(text) BETWEEN 1 AND 1000",
            name=op.f("ck_ai_partner_drafts_text_length"),
        ),
        sa.CheckConstraint(
            "(input_tokens IS NULL OR input_tokens >= 0) AND (output_tokens IS NULL OR output_tokens >= 0)",
            name=op.f("ck_ai_partner_drafts_tokens_positive"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["companies.id"],
            name=op.f("fk_ai_partner_drafts_tenant_id_companies"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["requested_by_user_id"],
            ["users.id"],
            name=op.f("fk_ai_partner_drafts_requested_by_user_id_users"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_partner_drafts")),
    )
    op.create_index(
        "ix_ai_partner_drafts_tenant_user_created",
        "ai_partner_drafts",
        ["tenant_id", "requested_by_user_id", "created_at"],
        unique=False,
    )

    op.execute("ALTER TABLE ai_partner_drafts ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE ai_partner_drafts FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON ai_partner_drafts "
        "USING (tenant_id = kora_current_tenant()) "
        "WITH CHECK (tenant_id = kora_current_tenant())"
    )
    op.execute("REVOKE ALL ON ai_partner_drafts FROM kora_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON ai_partner_drafts TO kora_app")


def downgrade() -> None:
    op.drop_index("ix_ai_partner_drafts_tenant_user_created", table_name="ai_partner_drafts")
    op.drop_table("ai_partner_drafts")
