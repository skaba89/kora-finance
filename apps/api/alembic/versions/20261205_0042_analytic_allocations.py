"""Stockage additif des ventilations, en lecture seule pour le runtime."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0042"
down_revision: str | None = "0041"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_unique_constraint(
        op.f("uq_analytic_centers_tenant_id_id"), "analytic_centers", ["tenant_id", "id"]
    )
    op.create_table(
        "analytic_allocations",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("line_id", sa.Uuid(), nullable=False),
        sa.Column("center_id", sa.Uuid(), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.PrimaryKeyConstraint("line_id", "center_id", name=op.f("pk_analytic_allocations")),
        sa.ForeignKeyConstraint(["tenant_id"], ["companies.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "line_id"],
            ["journal_lines.tenant_id", "journal_lines.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "center_id"],
            ["analytic_centers.tenant_id", "analytic_centers.id"],
            ondelete="RESTRICT",
        ),
    )
    op.execute("ALTER TABLE analytic_allocations ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE analytic_allocations FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON analytic_allocations "
        "USING (tenant_id = kora_current_tenant()) "
        "WITH CHECK (tenant_id = kora_current_tenant())"
    )
    op.execute("REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON analytic_allocations FROM kora_app")


def downgrade() -> None:
    op.drop_table("analytic_allocations")
    op.drop_constraint(
        op.f("uq_analytic_centers_tenant_id_id"), "analytic_centers", type_="unique"
    )
