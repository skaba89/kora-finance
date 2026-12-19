"""Imputation multi-comptes des lignes de vente et d'achat (L02).

Colonne facultative `account_id` sur les lignes de documents : NULL conserve le
comportement antérieur (compte choisi à la comptabilisation, sinon compte par défaut).
Clé étrangère composite (tenant_id, account_id) : le compte appartient au même dossier.

Révision : 0070
Parente  : 0069
Créée le : 2026-12-19
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0070"
down_revision: str | None = "0069"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLES = ("sales_document_lines", "purchase_document_lines")


def upgrade() -> None:
    for table in _TABLES:
        op.add_column(table, sa.Column("account_id", sa.Uuid(), nullable=True))
        op.create_foreign_key(
            op.f(f"fk_{table}_tenant_id_accounts"),
            table,
            "accounts",
            ["tenant_id", "account_id"],
            ["tenant_id", "id"],
            ondelete="RESTRICT",
        )


def downgrade() -> None:
    for table in _TABLES:
        op.drop_constraint(op.f(f"fk_{table}_tenant_id_accounts"), table, type_="foreignkey")
        op.drop_column(table, "account_id")
