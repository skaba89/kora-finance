"""Saisonnalité des budgets de charges (V07e) : profils mensuels versionnés.

Un profil est une liste de poids relatifs, un par mois de l'exercice ; le budget
courant (dernière révision) est réparti au prorata des poids, à l'unité près. Sans
profil, la répartition reste linéaire en jours. Historique additif : le runtime
n'a ni UPDATE ni DELETE.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0048"
down_revision: str | None = "0047"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "expense_budget_phasings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("budget_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("weights", postgresql.ARRAY(sa.BigInteger()), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_expense_budget_phasings")),
        sa.ForeignKeyConstraint(["tenant_id"], ["companies.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "budget_id"],
            ["expense_budgets.tenant_id", "expense_budgets.id"],
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "budget_id", "version"),
        sa.CheckConstraint("version >= 1", name="version_positive"),
        sa.CheckConstraint(
            "array_ndims(weights) = 1 AND cardinality(weights) BETWEEN 1 AND 24",
            name="weights_shape",
        ),
        sa.CheckConstraint(
            "0 <= ALL(weights) AND 1000000 >= ALL(weights) AND 0 < ANY(weights)",
            name="weights_range",
        ),
    )
    op.execute("ALTER TABLE expense_budget_phasings ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE expense_budget_phasings FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON expense_budget_phasings "
        "USING (tenant_id = kora_current_tenant()) "
        "WITH CHECK (tenant_id = kora_current_tenant())"
    )
    op.execute("REVOKE UPDATE, DELETE, TRUNCATE ON expense_budget_phasings FROM kora_app")
    op.execute("GRANT SELECT, INSERT ON expense_budget_phasings TO kora_app")


def downgrade() -> None:
    op.drop_table("expense_budget_phasings")
