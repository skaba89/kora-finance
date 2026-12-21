"""Historique du contrôle d'intégrité des données (P2-08b).

Table tenant sous RLS forcée, en ajout seul : le rôle applicatif peut lire et insérer,
jamais modifier ni supprimer. Un passage planifié est unique par exercice et par jour.

Révision : 0069
Parente  : 0068
Créée le : 2026-12-19
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0069"
down_revision: str | None = "0068"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "integrity_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("fiscal_year_id", sa.Uuid(), nullable=False),
        sa.Column("origin", sa.String(length=16), nullable=False),
        sa.Column("run_date", sa.Date(), nullable=False),
        sa.Column("requested_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("ok", sa.Boolean(), nullable=False),
        sa.Column("anomaly_count", sa.Integer(), nullable=False),
        sa.Column("results", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "origin IN ('manual', 'scheduled')", name=op.f("ck_integrity_runs_origin_valid")
        ),
        sa.CheckConstraint(
            "(origin = 'manual' AND requested_by_user_id IS NOT NULL) "
            "OR (origin = 'scheduled' AND requested_by_user_id IS NULL)",
            name=op.f("ck_integrity_runs_requester_coherent"),
        ),
        sa.CheckConstraint(
            "anomaly_count >= 0", name=op.f("ck_integrity_runs_anomaly_count_nonnegative")
        ),
        sa.CheckConstraint("ok = (anomaly_count = 0)", name=op.f("ck_integrity_runs_ok_coherent")),
        sa.ForeignKeyConstraint(
            ["requested_by_user_id"],
            ["users.id"],
            name=op.f("fk_integrity_runs_requested_by_user_id_users"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "fiscal_year_id"],
            ["fiscal_years.tenant_id", "fiscal_years.id"],
            name=op.f("fk_integrity_runs_tenant_id_fiscal_years"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["companies.id"],
            name=op.f("fk_integrity_runs_tenant_id_companies"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_integrity_runs")),
        sa.UniqueConstraint("tenant_id", "id", name=op.f("uq_integrity_runs_tenant_id_id")),
    )
    op.create_index(
        "ix_integrity_runs_tenant_year",
        "integrity_runs",
        ["tenant_id", "fiscal_year_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "uq_integrity_runs_scheduled_daily",
        "integrity_runs",
        ["tenant_id", "fiscal_year_id", "run_date"],
        unique=True,
        postgresql_where=sa.text("origin = 'scheduled'"),
    )
    op.execute("ALTER TABLE integrity_runs ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE integrity_runs FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON integrity_runs "
        "USING (tenant_id = kora_current_tenant()) "
        "WITH CHECK (tenant_id = kora_current_tenant())"
    )
    op.execute("REVOKE ALL ON integrity_runs FROM kora_app")
    op.execute("GRANT SELECT, INSERT ON integrity_runs TO kora_app")


def downgrade() -> None:
    op.drop_index(
        "uq_integrity_runs_scheduled_daily",
        table_name="integrity_runs",
        postgresql_where=sa.text("origin = 'scheduled'"),
    )
    op.drop_index("ix_integrity_runs_tenant_year", table_name="integrity_runs")
    op.drop_table("integrity_runs")
