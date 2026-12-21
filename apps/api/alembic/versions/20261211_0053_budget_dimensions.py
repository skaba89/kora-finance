"""Catalogue tenant des dimensions budgétaires (projet / département / site).

Persistance minimale P08-C : nature figée, code normalisé unique par nature et
dossier, libellé, indicateur d'activité. Aucune colonne ajoutée à
expense_budgets — les budgets existants restent inchangés (pas de double
unicité, pas de scénario ni d'import).

Révision : 0053
Parente  : 0052
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0053"
down_revision: str | None = "0052"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "budget_dimensions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("label", sa.String(length=200), nullable=False),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_budget_dimensions")),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["companies.id"],
            name=op.f("fk_budget_dimensions_tenant_id_companies"),
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "kind",
            "code",
            name=op.f("uq_budget_dimensions_tenant_id_kind_code"),
        ),
        sa.UniqueConstraint("tenant_id", "id", name=op.f("uq_budget_dimensions_tenant_id_id")),
        sa.CheckConstraint(
            "kind IN ('project', 'department', 'site')",
            name=op.f("ck_budget_dimensions_kind_known"),
        ),
        sa.CheckConstraint(
            "length(trim(code)) > 0", name=op.f("ck_budget_dimensions_code_present")
        ),
        sa.CheckConstraint(
            "length(trim(label)) > 0", name=op.f("ck_budget_dimensions_label_present")
        ),
    )
    op.execute("ALTER TABLE budget_dimensions ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE budget_dimensions FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON budget_dimensions "
        "USING (tenant_id = kora_current_tenant()) "
        "WITH CHECK (tenant_id = kora_current_tenant())"
    )
    op.execute("REVOKE UPDATE, DELETE, TRUNCATE ON budget_dimensions FROM kora_app")
    op.execute("GRANT SELECT, INSERT ON budget_dimensions TO kora_app")


def downgrade() -> None:
    op.drop_table("budget_dimensions")
