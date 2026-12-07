"""Demandes de démonstration (L15b) : table plateforme sans suppression runtime."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0046"
down_revision: str | None = "0045"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "demo_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("full_name", sa.String(120), nullable=False),
        sa.Column("company", sa.String(160), nullable=False),
        sa.Column("job_title", sa.String(120), nullable=True),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("phone", sa.String(32), nullable=True),
        sa.Column("sector", sa.String(32), nullable=False),
        sa.Column("company_size", sa.String(16), nullable=False),
        sa.Column("need", sa.Text(), nullable=True),
        sa.Column("locale", sa.String(2), nullable=False),
        sa.Column("consent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(16), server_default="NEW", nullable=False),
        sa.Column("status_changed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_demo_requests")),
        sa.CheckConstraint("length(btrim(full_name)) > 0", name="full_name_present"),
        sa.CheckConstraint("length(btrim(company)) > 0", name="company_present"),
        sa.CheckConstraint("position('@' in email) > 1", name="email_shape"),
        sa.CheckConstraint("need IS NULL OR length(need) <= 2000", name="need_length"),
        sa.CheckConstraint("locale IN ('fr', 'en')", name="locale_valid"),
        sa.CheckConstraint(
            "status IN ('NEW', 'CONTACTED', 'QUALIFIED', 'CLOSED')",
            name="status_valid",
        ),
    )
    op.create_index("ix_demo_requests_created_at", "demo_requests", ["created_at"])
    # Données personnelles de prospects : le runtime ne supprime rien (purge par
    # procédure de conservation validée, avec le rôle propriétaire).
    op.execute("REVOKE DELETE, TRUNCATE ON demo_requests FROM kora_app")


def downgrade() -> None:
    op.drop_index("ix_demo_requests_created_at", table_name="demo_requests")
    op.drop_table("demo_requests")
