"""Corrections versionnées des ventilations analytiques (V08d).

La ventilation initiale (`analytic_allocations`) n'est jamais modifiée : une
correction ajoute une version numérotée, motivée, avec ses parts. La ventilation
courante d'une ligne est la dernière version, sinon la ventilation initiale. Le
grand livre n'est pas touché. Le runtime n'a ni UPDATE ni DELETE.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0049"
down_revision: str | None = "0048"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("analytic_allocation_corrections", "analytic_correction_shares")


def upgrade() -> None:
    op.create_table(
        "analytic_allocation_corrections",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("line_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_analytic_allocation_corrections")),
        sa.ForeignKeyConstraint(["tenant_id"], ["companies.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "line_id"],
            ["journal_lines.tenant_id", "journal_lines.id"],
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "line_id", "version"),
        sa.UniqueConstraint("tenant_id", "id"),
        sa.CheckConstraint("version >= 1", name="version_positive"),
        sa.CheckConstraint("length(btrim(reason)) >= 3", name="reason_present"),
    )
    op.create_table(
        "analytic_correction_shares",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("correction_id", sa.Uuid(), nullable=False),
        sa.Column("center_id", sa.Uuid(), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.PrimaryKeyConstraint(
            "correction_id", "center_id", name=op.f("pk_analytic_correction_shares")
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["companies.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "correction_id"],
            ["analytic_allocation_corrections.tenant_id", "analytic_allocation_corrections.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "center_id"],
            ["analytic_centers.tenant_id", "analytic_centers.id"],
            ondelete="RESTRICT",
        ),
    )
    for table in TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} "
            "USING (tenant_id = kora_current_tenant()) "
            "WITH CHECK (tenant_id = kora_current_tenant())"
        )
        op.execute(f"REVOKE UPDATE, DELETE, TRUNCATE ON {table} FROM kora_app")
        op.execute(f"GRANT SELECT, INSERT ON {table} TO kora_app")


def downgrade() -> None:
    op.drop_table("analytic_correction_shares")
    op.drop_table("analytic_allocation_corrections")
