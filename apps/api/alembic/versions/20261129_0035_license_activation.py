"""Autorise la conversion essai → payé (activation) sous RLS, colonne seule."""

from collections.abc import Sequence

from alembic import op

revision: str = "0035"
down_revision: str | None = "0034"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("GRANT UPDATE (kind) ON commercial_license_periods TO kora_app")


def downgrade() -> None:
    op.execute("REVOKE UPDATE (kind) ON commercial_license_periods FROM kora_app")
