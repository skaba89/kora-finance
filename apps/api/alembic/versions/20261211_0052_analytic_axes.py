"""Catalogue tenant des axes analytiques (identité), sans ventilation.

Persistance minimale P07-C : code normalisé unique par dossier, libellé,
indicateur d'activité. Aucune table de ventilation par axe — les montants
restent portés par les centres (pas de double comptage).

Révision : 0052
Parente  : 0051
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0052"
down_revision: str | None = "0051"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "analytic_axes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("label", sa.String(length=200), nullable=False),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_analytic_axes")),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["companies.id"],
            name=op.f("fk_analytic_axes_tenant_id_companies"),
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "code", name=op.f("uq_analytic_axes_tenant_id_code")),
        sa.UniqueConstraint("tenant_id", "id", name=op.f("uq_analytic_axes_tenant_id_id")),
        sa.CheckConstraint("length(trim(code)) > 0", name=op.f("ck_analytic_axes_code_present")),
        sa.CheckConstraint("length(trim(label)) > 0", name=op.f("ck_analytic_axes_label_present")),
    )
    op.execute("ALTER TABLE analytic_axes ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE analytic_axes FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON analytic_axes "
        "USING (tenant_id = kora_current_tenant()) "
        "WITH CHECK (tenant_id = kora_current_tenant())"
    )
    op.execute("REVOKE UPDATE, DELETE, TRUNCATE ON analytic_axes FROM kora_app")
    op.execute("GRANT SELECT, INSERT ON analytic_axes TO kora_app")


def downgrade() -> None:
    op.drop_table("analytic_axes")
