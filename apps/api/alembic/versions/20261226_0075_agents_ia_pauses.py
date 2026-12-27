"""Pause d'un agent IA pour un dossier (A10b).

`ai_agent_pauses`, table tenant sous RLS forcée : une ligne par (dossier, agent) en
pause. Tant qu'elle existe, aucune exécution de cet agent n'est créée pour le dossier et
celles qui attendent en file sont annulées au moment d'être prises. La reprise supprime
la ligne ; l'historique des pauses et reprises est dans le journal d'audit chaîné.

Révision : 0075
Parente  : 0074
Créée le : 2026-12-26
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0075"
down_revision: str | None = "0074"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ai_agent_pauses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("agent", sa.String(length=64), nullable=False),
        sa.Column("paused_by_user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["paused_by_user_id"],
            ["users.id"],
            name=op.f("fk_ai_agent_pauses_paused_by_user_id_users"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["companies.id"],
            name=op.f("fk_ai_agent_pauses_tenant_id_companies"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_agent_pauses")),
        sa.UniqueConstraint("tenant_id", "agent", name=op.f("uq_ai_agent_pauses_tenant_id_agent")),
    )
    op.execute("ALTER TABLE ai_agent_pauses ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE ai_agent_pauses FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON ai_agent_pauses "
        "USING (tenant_id = kora_current_tenant()) "
        "WITH CHECK (tenant_id = kora_current_tenant())"
    )
    op.execute("REVOKE ALL ON ai_agent_pauses FROM kora_app")
    op.execute("GRANT SELECT, INSERT, DELETE ON ai_agent_pauses TO kora_app")


def downgrade() -> None:
    op.drop_table("ai_agent_pauses")
