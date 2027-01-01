"""Rappel de fin d'exercice : date d'envoi du rappel e-mail, une fois par exercice.

`fiscal_years.renewal_reminded_on` est posée par une mise à jour conditionnelle
(`IS NULL`) au moment où le rappel est enregistré : deux balayages concurrents ne
produisent jamais deux rappels pour le même exercice. Colonne facultative, sans défaut :
aucune donnée existante n'est modifiée.

Révision : 0083
Parente  : 0082
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0083"
down_revision: str | None = "0082"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("fiscal_years", sa.Column("renewal_reminded_on", sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column("fiscal_years", "renewal_reminded_on")
