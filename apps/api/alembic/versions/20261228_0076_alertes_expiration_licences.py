"""Alertes d'expiration de licence (D2-a).

`license_expiry_notices`, table tenant sous RLS forcée : une ligne par alerte envoyée
(période, palier 30/7/1 jour(s) avant la fin ou 0 = expirée). L'unicité
(license_id, threshold_days) garantit qu'une alerte n'est jamais envoyée deux fois, même si
le balayage quotidien tourne plusieurs fois. Aucune incidence sur les droits du dossier.

Révision : 0076
Parente  : 0075
Créée le : 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0076"
down_revision: str | None = "0075"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "license_expiry_notices",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("license_id", sa.Uuid(), nullable=False),
        sa.Column("threshold_days", sa.Integer(), nullable=False),
        sa.Column("sent_on", sa.Date(), nullable=False),
        sa.CheckConstraint(
            "threshold_days IN (30, 7, 1, 0)",
            name=op.f("ck_license_expiry_notices_threshold_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["license_id"],
            ["commercial_license_periods.id"],
            name=op.f("fk_license_expiry_notices_license_id_commercial_license_periods"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["companies.id"],
            name=op.f("fk_license_expiry_notices_tenant_id_companies"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_license_expiry_notices")),
        sa.UniqueConstraint(
            "license_id",
            "threshold_days",
            name=op.f("uq_license_expiry_notices_license_id_threshold_days"),
        ),
    )
    op.create_index(
        op.f("ix_license_expiry_notices_tenant_id"), "license_expiry_notices", ["tenant_id"]
    )
    op.execute("ALTER TABLE license_expiry_notices ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE license_expiry_notices FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON license_expiry_notices "
        "USING (tenant_id = kora_current_tenant()) "
        "WITH CHECK (tenant_id = kora_current_tenant())"
    )
    op.execute("REVOKE ALL ON license_expiry_notices FROM kora_app")
    op.execute("GRANT SELECT, INSERT ON license_expiry_notices TO kora_app")


def downgrade() -> None:
    op.drop_table("license_expiry_notices")
