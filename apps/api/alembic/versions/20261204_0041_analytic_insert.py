"""Autorise la création des centres analytiques sans modification ni suppression."""

from collections.abc import Sequence

from alembic import op

revision: str = "0041"
down_revision: str | None = "0040"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("GRANT INSERT ON analytic_centers TO kora_app")


def downgrade() -> None:
    op.execute("REVOKE INSERT ON analytic_centers FROM kora_app")
