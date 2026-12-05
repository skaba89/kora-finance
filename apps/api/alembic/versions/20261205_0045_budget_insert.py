"""Autorise la création additive des budgets de charges."""

from collections.abc import Sequence

from alembic import op

revision: str = "0045"
down_revision: str | None = "0044"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("GRANT INSERT ON expense_budgets TO kora_app")


def downgrade() -> None:
    op.execute("REVOKE INSERT ON expense_budgets FROM kora_app")
