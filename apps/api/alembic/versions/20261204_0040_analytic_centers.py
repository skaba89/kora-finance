"""Référentiel additif des centres analytiques, isolé par dossier."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0040"
down_revision: str | None = "0039"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "analytic_centers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("label", sa.String(200), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_analytic_centers")),
        sa.ForeignKeyConstraint(["tenant_id"], ["companies.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("tenant_id", "code"),
        sa.CheckConstraint("length(trim(code)) > 0", name="code_present"),
        sa.CheckConstraint("length(trim(label)) > 0", name="label_present"),
    )
    op.execute("ALTER TABLE analytic_centers ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE analytic_centers FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON analytic_centers "
        "USING (tenant_id = kora_current_tenant()) "
        "WITH CHECK (tenant_id = kora_current_tenant())"
    )
    op.execute("REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON analytic_centers FROM kora_app")


def downgrade() -> None:
    op.drop_table("analytic_centers")
