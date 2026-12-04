"""Autorise la création des immobilisations, sans modification ni suppression."""

from collections.abc import Sequence

from alembic import op

revision: str = "0039"
down_revision: str | None = "0038"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("GRANT INSERT ON fixed_assets TO kora_app")


def downgrade() -> None:
    op.execute("REVOKE INSERT ON fixed_assets FROM kora_app")
