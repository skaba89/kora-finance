"""Révisions auditées des budgets de charges (V07d) : historique additif.

Le montant initial reste dans `expense_budgets` (jamais modifié) ; chaque révision
est une nouvelle ligne numérotée. Le runtime n'a ni UPDATE ni DELETE.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0047"
down_revision: str | None = "0046"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_expense_budgets_tenant_id_id", "expense_budgets", ["tenant_id", "id"]
    )
    op.create_table(
        "expense_budget_revisions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("budget_id", sa.Uuid(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_expense_budget_revisions")),
        sa.ForeignKeyConstraint(["tenant_id"], ["companies.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "budget_id"],
            ["expense_budgets.tenant_id", "expense_budgets.id"],
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "budget_id", "revision"),
        sa.CheckConstraint("revision >= 1", name="revision_positive"),
        sa.CheckConstraint("amount >= 0", name="amount_nonnegative"),
        sa.CheckConstraint("length(btrim(reason)) >= 3", name="reason_present"),
    )
    op.execute("ALTER TABLE expense_budget_revisions ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE expense_budget_revisions FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON expense_budget_revisions "
        "USING (tenant_id = kora_current_tenant()) "
        "WITH CHECK (tenant_id = kora_current_tenant())"
    )
    op.execute("REVOKE UPDATE, DELETE, TRUNCATE ON expense_budget_revisions FROM kora_app")
    op.execute("GRANT SELECT, INSERT ON expense_budget_revisions TO kora_app")


def downgrade() -> None:
    op.drop_table("expense_budget_revisions")
    op.drop_constraint("uq_expense_budgets_tenant_id_id", "expense_budgets", type_="unique")
