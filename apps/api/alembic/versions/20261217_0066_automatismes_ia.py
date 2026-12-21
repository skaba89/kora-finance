"""Assistant IA 7F : déclenchements automatiques par dossier.

`ai_automation_settings` : une ligne par dossier, tout désactivé par défaut. Le rôle
applicatif lit, insère et met à jour, sans jamais supprimer. RLS forcée.

Révision : 0066
Parente  : 0065
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0066"
down_revision: str | None = "0065"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ai_automation_settings",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column(
            "draft_from_attachment", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column(
            "categorize_statements", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("revision", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("updated_by_user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "revision >= 0", name=op.f("ck_ai_automation_settings_revision_positive")
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["companies.id"],
            name=op.f("fk_ai_automation_settings_tenant_id_companies"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by_user_id"],
            ["users.id"],
            name=op.f("fk_ai_automation_settings_updated_by_user_id_users"),
        ),
        sa.PrimaryKeyConstraint("tenant_id", name=op.f("pk_ai_automation_settings")),
    )
    op.execute("ALTER TABLE ai_automation_settings ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE ai_automation_settings FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON ai_automation_settings "
        "USING (tenant_id = kora_current_tenant()) "
        "WITH CHECK (tenant_id = kora_current_tenant())"
    )
    op.execute("REVOKE ALL ON ai_automation_settings FROM kora_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON ai_automation_settings TO kora_app")


def downgrade() -> None:
    op.drop_table("ai_automation_settings")
