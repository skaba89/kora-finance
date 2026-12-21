"""Relances automatiques : message rédigé par l'IA (7F3).

`ai_message` : la politique de relance automatique du dossier joint à chaque relance
le paragraphe rédigé par l'IA (sans chiffre, contrôlé par Kora) ; FALSE conserve le
texte fixe. `ai_message_user_id` : la personne qui a activé l'option, au nom de qui
les demandes à l'IA sont comptées (plafonds de coût) ; NULL si son compte disparaît.

Révision : 0071
Parente  : 0070
Créée le : 2026-12-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0071"
down_revision: str | None = "0070"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "sales_reminder_policies",
        sa.Column("ai_message", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column(
        "sales_reminder_policies", sa.Column("ai_message_user_id", sa.Uuid(), nullable=True)
    )
    op.create_foreign_key(
        op.f("fk_sales_reminder_policies_ai_message_user_id_users"),
        "sales_reminder_policies",
        "users",
        ["ai_message_user_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("fk_sales_reminder_policies_ai_message_user_id_users"),
        "sales_reminder_policies",
        type_="foreignkey",
    )
    op.drop_column("sales_reminder_policies", "ai_message_user_id")
    op.drop_column("sales_reminder_policies", "ai_message")
