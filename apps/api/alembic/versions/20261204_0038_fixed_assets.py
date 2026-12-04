"""Registre additif des immobilisations, isolé par dossier."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0038"
down_revision: str | None = "0037"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "fixed_assets",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("label", sa.String(200), nullable=False),
        sa.Column("acquired_on", sa.Date(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("cost", sa.BigInteger(), nullable=False),
        sa.Column("residual", sa.BigInteger(), nullable=False),
        sa.Column("periods", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_fixed_assets")),
        sa.ForeignKeyConstraint(["tenant_id"], ["companies.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("tenant_id", "code"),
        sa.CheckConstraint("length(trim(code)) > 0", name="code_present"),
        sa.CheckConstraint("length(trim(label)) > 0", name="label_present"),
        sa.CheckConstraint("currency ~ '^[A-Z]{3}$'", name="currency_valid"),
        sa.CheckConstraint(
            "cost >= 0 AND residual >= 0 AND residual <= cost", name="amounts_valid"
        ),
        sa.CheckConstraint("periods BETWEEN 1 AND 1200", name="periods_valid"),
    )
    op.execute("ALTER TABLE fixed_assets ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE fixed_assets FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON fixed_assets "
        "USING (tenant_id = kora_current_tenant()) "
        "WITH CHECK (tenant_id = kora_current_tenant())"
    )
    op.execute("REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON fixed_assets FROM kora_app")


def downgrade() -> None:
    op.drop_table("fixed_assets")
