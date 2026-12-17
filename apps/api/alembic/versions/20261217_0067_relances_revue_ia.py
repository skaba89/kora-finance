"""Assistant IA 7F2 : revue commentée hebdomadaire et relances rédigées par l'IA.

- `ai_automation_settings` : deux déclenchements de plus (désactivés par défaut) et la
  date de leur dernière exécution planifiée ;
- `ai_reminder_drafts` : message de relance rédigé par l'IA, un par facture et par
  niveau ; le rôle applicatif lit et insère, sans modifier ni supprimer. RLS forcée.

Révision : 0067
Parente  : 0066
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0067"
down_revision: str | None = "0066"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "ai_automation_settings",
        sa.Column("weekly_review", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column(
        "ai_automation_settings",
        sa.Column("reminder_drafts", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column(
        "ai_automation_settings", sa.Column("weekly_review_ran_on", sa.Date(), nullable=True)
    )
    op.add_column(
        "ai_automation_settings", sa.Column("reminder_drafts_ran_on", sa.Date(), nullable=True)
    )

    op.create_table(
        "ai_reminder_drafts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("level", sa.Integer(), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("model", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("level >= 1", name=op.f("ck_ai_reminder_drafts_level_valid")),
        sa.CheckConstraint(
            "char_length(message) BETWEEN 1 AND 800",
            name=op.f("ck_ai_reminder_drafts_message_length"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["companies.id"],
            name=op.f("fk_ai_reminder_drafts_tenant_id_companies"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "document_id"],
            ["sales_documents.tenant_id", "sales_documents.id"],
            name=op.f("fk_ai_reminder_drafts_tenant_id_sales_documents"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_reminder_drafts")),
        sa.UniqueConstraint(
            "tenant_id",
            "document_id",
            "level",
            name=op.f("uq_ai_reminder_drafts_tenant_id_document_id_level"),
        ),
    )
    op.execute("ALTER TABLE ai_reminder_drafts ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE ai_reminder_drafts FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON ai_reminder_drafts "
        "USING (tenant_id = kora_current_tenant()) "
        "WITH CHECK (tenant_id = kora_current_tenant())"
    )
    op.execute("REVOKE ALL ON ai_reminder_drafts FROM kora_app")
    op.execute("GRANT SELECT, INSERT ON ai_reminder_drafts TO kora_app")


def downgrade() -> None:
    op.drop_table("ai_reminder_drafts")
    op.drop_column("ai_automation_settings", "reminder_drafts_ran_on")
    op.drop_column("ai_automation_settings", "weekly_review_ran_on")
    op.drop_column("ai_automation_settings", "reminder_drafts")
    op.drop_column("ai_automation_settings", "weekly_review")
