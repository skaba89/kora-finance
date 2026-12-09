"""Assistant IA 7A : lectures assistées des pièces (table tenant, RLS forcée).

- `attachments` reçoit l'unicité `(tenant_id, id)`, cible de la clé étrangère
  composite : une lecture ne peut désigner que la pièce de son propre dossier.
- `attachment_readings` : une ligne par pièce ; le rôle applicatif lit, insère et
  met à jour (réessai d'une lecture échouée), sans jamais supprimer — la ligne
  disparaît avec sa pièce (cascade).

Révision : 0051
Parente  : 0050
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0051"
down_revision: str | None = "0050"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_unique_constraint(
        op.f("uq_attachments_tenant_id_id"), "attachments", ["tenant_id", "id"]
    )
    op.create_table(
        "attachment_readings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("attachment_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("text", sa.Text(), nullable=True),
        sa.Column("text_truncated", sa.Boolean(), nullable=False),
        sa.Column("pages", sa.Integer(), nullable=True),
        sa.Column("confidence_pct", sa.Integer(), nullable=True),
        sa.Column("suggestions", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("error_code", sa.String(length=40), nullable=True),
        sa.Column("model", sa.String(length=64), nullable=True),
        sa.Column("requested_by_user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'succeeded', 'failed')",
            name=op.f("ck_attachment_readings_status_valid"),
        ),
        sa.CheckConstraint(
            "confidence_pct IS NULL OR confidence_pct BETWEEN 0 AND 100",
            name=op.f("ck_attachment_readings_confidence_range"),
        ),
        sa.CheckConstraint(
            "pages IS NULL OR pages >= 0", name=op.f("ck_attachment_readings_pages_positive")
        ),
        sa.CheckConstraint(
            "(status = 'failed') = (error_code IS NOT NULL)",
            name=op.f("ck_attachment_readings_error_iff_failed"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "attachment_id"],
            ["attachments.tenant_id", "attachments.id"],
            name=op.f("fk_attachment_readings_tenant_id_attachments"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["companies.id"],
            name=op.f("fk_attachment_readings_tenant_id_companies"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["requested_by_user_id"],
            ["users.id"],
            name=op.f("fk_attachment_readings_requested_by_user_id_users"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_attachment_readings")),
        sa.UniqueConstraint(
            "tenant_id",
            "attachment_id",
            name=op.f("uq_attachment_readings_tenant_id_attachment_id"),
        ),
    )

    op.execute("ALTER TABLE attachment_readings ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE attachment_readings FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON attachment_readings "
        "USING (tenant_id = kora_current_tenant()) "
        "WITH CHECK (tenant_id = kora_current_tenant())"
    )
    op.execute("REVOKE ALL ON attachment_readings FROM kora_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON attachment_readings TO kora_app")


def downgrade() -> None:
    op.drop_table("attachment_readings")
    op.drop_constraint(op.f("uq_attachments_tenant_id_id"), "attachments", type_="unique")
