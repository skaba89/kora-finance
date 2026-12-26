"""Motif de rejet des propositions des agents IA (A10b).

Colonne `decision_reason` de `ai_agent_proposals` : texte libre facultatif saisi par la
personne qui rejette une proposition (500 caractères au plus, jamais vide). Il n'existe
que pour une proposition rejetée ; il sert à expliquer la décision dans l'écran et dans
le journal d'audit.

Révision : 0074
Parente  : 0073
Créée le : 2026-12-26
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0074"
down_revision: str | None = "0073"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("ai_agent_proposals", sa.Column("decision_reason", sa.Text(), nullable=True))
    op.create_check_constraint(
        op.f("ck_ai_agent_proposals_reason_only_rejected"),
        "ai_agent_proposals",
        "decision_reason IS NULL OR status = 'REJECTED'",
    )
    op.create_check_constraint(
        op.f("ck_ai_agent_proposals_reason_length"),
        "ai_agent_proposals",
        "decision_reason IS NULL OR char_length(btrim(decision_reason)) BETWEEN 1 AND 500",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_ai_agent_proposals_reason_length"), "ai_agent_proposals", type_="check"
    )
    op.drop_constraint(
        op.f("ck_ai_agent_proposals_reason_only_rejected"), "ai_agent_proposals", type_="check"
    )
    op.drop_column("ai_agent_proposals", "decision_reason")
