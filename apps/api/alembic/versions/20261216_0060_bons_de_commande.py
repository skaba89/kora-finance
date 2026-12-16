"""Bons de commande fournisseurs et circuit d'approbation (L03).

- `purchase_orders`, `purchase_order_lines` : tables tenant, RLS forcée.
- Un bon soumis n'est plus modifiable : seuls son statut et les traces de décision
  ou d'annulation évoluent, selon les transitions admises (soumis → approuvé, refusé
  ou annulé ; approuvé → annulé). Seul un brouillon se supprime ; les lignes d'un
  bon non brouillon sont figées (déclencheurs).
- `purchase_documents.purchase_order_id` rattache une facture fournisseur au bon
  approuvé dont elle est issue (facture seulement, jamais un avoir).
- `document_sequences.doc_kind` accepte 'purchase_order' : numérotation BC par
  exercice, même compteur verrouillé que les ventes et les achats.

Révision : 0060
Parente  : 0059
Créée le : 2026-12-16 06:46:28.804401+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0060"
down_revision: str | None = "0059"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_KIND_CHECK_0021 = (
    "doc_kind IN ('quote', 'invoice', 'credit_note', 'supplier_invoice', 'supplier_credit_note')"
)
_KIND_CHECK_0060 = (
    "doc_kind IN ('quote', 'invoice', 'credit_note', 'supplier_invoice', "
    "'supplier_credit_note', 'purchase_order')"
)

_PROTECT_ORDER = """
CREATE FUNCTION kora_purchase_order_protect() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        IF OLD.status <> 'DRAFT' THEN
            RAISE EXCEPTION 'Bon de commande % soumis : suppression interdite', OLD.id
                USING ERRCODE = 'integrity_constraint_violation';
        END IF;
        RETURN OLD;
    END IF;
    IF OLD.status = 'DRAFT' THEN
        RETURN NEW;
    END IF;
    IF NEW.tenant_id IS DISTINCT FROM OLD.tenant_id
        OR NEW.fiscal_year_id IS DISTINCT FROM OLD.fiscal_year_id
        OR NEW.number IS DISTINCT FROM OLD.number
        OR NEW.partner_id IS DISTINCT FROM OLD.partner_id
        OR NEW.order_date IS DISTINCT FROM OLD.order_date
        OR NEW.expected_on IS DISTINCT FROM OLD.expected_on
        OR NEW.reference IS DISTINCT FROM OLD.reference
        OR NEW.notes IS DISTINCT FROM OLD.notes
        OR NEW.currency IS DISTINCT FROM OLD.currency
        OR NEW.total_ht IS DISTINCT FROM OLD.total_ht
        OR NEW.total_tax IS DISTINCT FROM OLD.total_tax
        OR NEW.total_ttc IS DISTINCT FROM OLD.total_ttc
        OR NEW.created_by_user_id IS DISTINCT FROM OLD.created_by_user_id
        OR NEW.submitted_by_user_id IS DISTINCT FROM OLD.submitted_by_user_id
        OR NEW.submitted_at IS DISTINCT FROM OLD.submitted_at THEN
        RAISE EXCEPTION 'Bon de commande % soumis : contenu figé', OLD.id
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF NOT (
        (OLD.status = 'SUBMITTED' AND NEW.status IN ('APPROVED', 'REJECTED', 'CANCELLED'))
        OR (OLD.status = 'APPROVED' AND NEW.status = 'CANCELLED')
    ) THEN
        RAISE EXCEPTION 'Bon de commande % : passage de % à % interdit',
            OLD.id, OLD.status, NEW.status
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF OLD.status = 'APPROVED' AND (
        NEW.decided_by_user_id IS DISTINCT FROM OLD.decided_by_user_id
        OR NEW.decided_at IS DISTINCT FROM OLD.decided_at
        OR NEW.decision_comment IS DISTINCT FROM OLD.decision_comment
        OR NEW.self_approved IS DISTINCT FROM OLD.self_approved
    ) THEN
        RAISE EXCEPTION 'Bon de commande % : décision figée', OLD.id
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END
$$
"""

_PROTECT_LINES = """
CREATE FUNCTION kora_purchase_order_line_protect() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    parent_status text;
BEGIN
    SELECT status INTO parent_status FROM purchase_orders
    WHERE tenant_id = CASE WHEN TG_OP = 'DELETE' THEN OLD.tenant_id ELSE NEW.tenant_id END
      AND id = CASE WHEN TG_OP = 'DELETE' THEN OLD.order_id ELSE NEW.order_id END;
    -- Bon absent : suppression en cascade d'un brouillon déjà retiré.
    IF parent_status IS NOT NULL AND parent_status <> 'DRAFT' THEN
        RAISE EXCEPTION 'Ligne d''un bon de commande soumis : % interdit', TG_OP
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF TG_OP = 'UPDATE' AND (NEW.order_id IS DISTINCT FROM OLD.order_id
        OR NEW.tenant_id IS DISTINCT FROM OLD.tenant_id) THEN
        RAISE EXCEPTION 'Ligne de bon de commande : rattachement figé'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;
END
$$
"""


def upgrade() -> None:
    op.create_table(
        "purchase_orders",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("fiscal_year_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="DRAFT", nullable=False),
        sa.Column("number", sa.Integer(), nullable=True),
        sa.Column("partner_id", sa.Uuid(), nullable=False),
        sa.Column("order_date", sa.Date(), nullable=False),
        sa.Column("expected_on", sa.Date(), nullable=True),
        sa.Column("reference", sa.String(length=100), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("currency", sa.String(length=3), server_default="GNF", nullable=False),
        sa.Column("total_ht", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("total_tax", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("total_ttc", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("submitted_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decided_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_comment", sa.Text(), nullable=True),
        sa.Column("self_approved", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("cancelled_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancel_reason", sa.Text(), nullable=True),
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
        sa.CheckConstraint(
            "(status = 'CANCELLED') = (cancelled_at IS NOT NULL) AND (status <> 'CANCELLED' OR "
            "(cancelled_by_user_id IS NOT NULL AND length(trim(coalesce(cancel_reason, ''))) > 0))",
            name=op.f("ck_purchase_orders_cancellation_recorded"),
        ),
        sa.CheckConstraint(
            "(status = 'DRAFT' AND number IS NULL AND submitted_at IS NULL) OR (status <> 'DRAFT' "
            "AND number IS NOT NULL AND submitted_at IS NOT NULL AND submitted_by_user_id IS NOT NULL)",
            name=op.f("ck_purchase_orders_number_follows_submission"),
        ),
        sa.CheckConstraint(
            "NOT self_approved OR status IN ('APPROVED', 'CANCELLED')",
            name=op.f("ck_purchase_orders_self_approval_only_when_approved"),
        ),
        sa.CheckConstraint(
            "status <> 'REJECTED' OR length(trim(coalesce(decision_comment, ''))) > 0",
            name=op.f("ck_purchase_orders_rejection_reason_required"),
        ),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'SUBMITTED', 'APPROVED', 'REJECTED', 'CANCELLED')",
            name=op.f("ck_purchase_orders_status_valid"),
        ),
        sa.CheckConstraint(
            "status NOT IN ('APPROVED', 'REJECTED') OR "
            "(decided_at IS NOT NULL AND decided_by_user_id IS NOT NULL)",
            name=op.f("ck_purchase_orders_decision_recorded"),
        ),
        sa.CheckConstraint(
            "expected_on IS NULL OR expected_on >= order_date",
            name=op.f("ck_purchase_orders_expected_after_order"),
        ),
        sa.CheckConstraint(
            "length(trim(currency)) = 3", name=op.f("ck_purchase_orders_currency_iso4217")
        ),
        sa.CheckConstraint(
            "notes IS NULL OR length(trim(notes)) > 0",
            name=op.f("ck_purchase_orders_notes_not_blank"),
        ),
        sa.CheckConstraint(
            "reference IS NULL OR length(trim(reference)) > 0",
            name=op.f("ck_purchase_orders_reference_not_blank"),
        ),
        sa.CheckConstraint(
            "total_ht >= 0 AND total_tax >= 0 AND total_ttc >= 0",
            name=op.f("ck_purchase_orders_totals_non_negative"),
        ),
        sa.ForeignKeyConstraint(
            ["cancelled_by_user_id"],
            ["users.id"],
            name=op.f("fk_purchase_orders_cancelled_by_user_id_users"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_purchase_orders_created_by_user_id_users"),
        ),
        sa.ForeignKeyConstraint(
            ["decided_by_user_id"],
            ["users.id"],
            name=op.f("fk_purchase_orders_decided_by_user_id_users"),
        ),
        sa.ForeignKeyConstraint(
            ["submitted_by_user_id"],
            ["users.id"],
            name=op.f("fk_purchase_orders_submitted_by_user_id_users"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "fiscal_year_id"],
            ["fiscal_years.tenant_id", "fiscal_years.id"],
            name=op.f("fk_purchase_orders_tenant_id_fiscal_years"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "partner_id"],
            ["partners.tenant_id", "partners.id"],
            name=op.f("fk_purchase_orders_tenant_id_partners"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["companies.id"],
            name=op.f("fk_purchase_orders_tenant_id_companies"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_orders")),
        sa.UniqueConstraint("tenant_id", "id", name=op.f("uq_purchase_orders_tenant_id_id")),
    )
    op.create_index(
        "ix_purchase_orders_tenant_date",
        "purchase_orders",
        ["tenant_id", "order_date"],
        unique=False,
    )
    op.create_index(
        op.f("ix_purchase_orders_tenant_id"), "purchase_orders", ["tenant_id"], unique=False
    )
    op.create_index(
        "ix_purchase_orders_tenant_partner",
        "purchase_orders",
        ["tenant_id", "partner_id"],
        unique=False,
    )
    op.create_index(
        "ix_purchase_orders_tenant_status", "purchase_orders", ["tenant_id", "status"], unique=False
    )
    op.create_index(
        "uq_purchase_orders_number",
        "purchase_orders",
        ["tenant_id", "fiscal_year_id", "number"],
        unique=True,
        postgresql_where=sa.text("number IS NOT NULL"),
    )
    op.create_table(
        "purchase_order_lines",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("line_no", sa.SmallInteger(), nullable=False),
        sa.Column("label", sa.String(length=200), nullable=False),
        sa.Column("quantity", sa.BigInteger(), nullable=False),
        sa.Column("unit_price_ht", sa.BigInteger(), nullable=False),
        sa.Column("discount_bp", sa.Integer(), server_default="0", nullable=False),
        sa.Column("tax_rate_id", sa.Uuid(), nullable=True),
        sa.Column("tax_bp_snapshot", sa.Integer(), nullable=True),
        sa.Column("line_ht", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("line_tax", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("line_ttc", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("tax_exempt_reason", sa.String(length=200), nullable=True),
        sa.CheckConstraint(
            "discount_bp BETWEEN 0 AND 10000",
            name=op.f("ck_purchase_order_lines_discount_bp_range"),
        ),
        sa.CheckConstraint(
            "length(trim(label)) > 0", name=op.f("ck_purchase_order_lines_label_not_blank")
        ),
        sa.CheckConstraint(
            "line_no BETWEEN 1 AND 50", name=op.f("ck_purchase_order_lines_line_no_range")
        ),
        sa.CheckConstraint("quantity > 0", name=op.f("ck_purchase_order_lines_quantity_positive")),
        sa.CheckConstraint(
            "tax_exempt_reason IS NULL OR length(trim(tax_exempt_reason)) > 0",
            name=op.f("ck_purchase_order_lines_tax_exempt_reason_not_blank"),
        ),
        sa.CheckConstraint(
            "unit_price_ht >= 0", name=op.f("ck_purchase_order_lines_unit_price_non_negative")
        ),
        sa.ForeignKeyConstraint(
            ["tax_rate_id"],
            ["tax_rates.id"],
            name=op.f("fk_purchase_order_lines_tax_rate_id_tax_rates"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "order_id"],
            ["purchase_orders.tenant_id", "purchase_orders.id"],
            name=op.f("fk_purchase_order_lines_tenant_id_purchase_orders"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["companies.id"],
            name=op.f("fk_purchase_order_lines_tenant_id_companies"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_order_lines")),
        sa.UniqueConstraint(
            "tenant_id",
            "order_id",
            "line_no",
            name=op.f("uq_purchase_order_lines_tenant_id_order_id_line_no"),
        ),
    )
    op.create_index(
        op.f("ix_purchase_order_lines_tenant_id"),
        "purchase_order_lines",
        ["tenant_id"],
        unique=False,
    )
    op.create_index(
        "ix_purchase_order_lines_tenant_order",
        "purchase_order_lines",
        ["tenant_id", "order_id"],
        unique=False,
    )
    op.add_column("purchase_documents", sa.Column("purchase_order_id", sa.Uuid(), nullable=True))
    op.create_index(
        "ix_purchase_documents_tenant_order",
        "purchase_documents",
        ["tenant_id", "purchase_order_id"],
        unique=False,
    )
    op.create_foreign_key(
        op.f("fk_purchase_documents_tenant_id_purchase_orders"),
        "purchase_documents",
        "purchase_orders",
        ["tenant_id", "purchase_order_id"],
        ["tenant_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        "order_only_on_invoice",
        "purchase_documents",
        "purchase_order_id IS NULL OR doc_kind = 'supplier_invoice'",
    )

    # Numérotation BC : le compteur partagé accepte le type 'purchase_order'.
    op.drop_constraint(
        op.f("ck_document_sequences_doc_kind_valid"), "document_sequences", type_="check"
    )
    op.create_check_constraint("doc_kind_valid", "document_sequences", _KIND_CHECK_0060)

    for table in ("purchase_orders", "purchase_order_lines"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} "
            "USING (tenant_id = kora_current_tenant()) "
            "WITH CHECK (tenant_id = kora_current_tenant())"
        )

    op.execute(_PROTECT_ORDER)
    op.execute(
        "CREATE TRIGGER purchase_orders_protect BEFORE UPDATE OR DELETE ON purchase_orders "
        "FOR EACH ROW EXECUTE FUNCTION kora_purchase_order_protect()"
    )
    op.execute(_PROTECT_LINES)
    op.execute(
        "CREATE TRIGGER purchase_order_lines_protect "
        "BEFORE INSERT OR UPDATE OR DELETE ON purchase_order_lines "
        "FOR EACH ROW EXECUTE FUNCTION kora_purchase_order_line_protect()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS purchase_order_lines_protect ON purchase_order_lines")
    op.execute("DROP FUNCTION IF EXISTS kora_purchase_order_line_protect()")
    op.execute("DROP TRIGGER IF EXISTS purchase_orders_protect ON purchase_orders")
    op.execute("DROP FUNCTION IF EXISTS kora_purchase_order_protect()")
    # Le compteur BC disparaît avec les bons ; la RLS forcée de document_sequences
    # (0017) est levée le temps du DELETE, comme dans le downgrade de 0021.
    op.execute("ALTER TABLE document_sequences NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE document_sequences DISABLE ROW LEVEL SECURITY")
    op.execute("DELETE FROM document_sequences WHERE doc_kind = 'purchase_order'")
    op.drop_constraint(
        op.f("ck_document_sequences_doc_kind_valid"), "document_sequences", type_="check"
    )
    op.create_check_constraint("doc_kind_valid", "document_sequences", _KIND_CHECK_0021)
    op.execute("ALTER TABLE document_sequences ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE document_sequences FORCE ROW LEVEL SECURITY")
    op.drop_constraint(
        op.f("ck_purchase_documents_order_only_on_invoice"), "purchase_documents", type_="check"
    )
    op.drop_constraint(
        op.f("fk_purchase_documents_tenant_id_purchase_orders"),
        "purchase_documents",
        type_="foreignkey",
    )
    op.drop_index("ix_purchase_documents_tenant_order", table_name="purchase_documents")
    op.drop_column("purchase_documents", "purchase_order_id")
    op.drop_index("ix_purchase_order_lines_tenant_order", table_name="purchase_order_lines")
    op.drop_index(op.f("ix_purchase_order_lines_tenant_id"), table_name="purchase_order_lines")
    op.drop_table("purchase_order_lines")
    op.drop_index(
        "uq_purchase_orders_number",
        table_name="purchase_orders",
        postgresql_where=sa.text("number IS NOT NULL"),
    )
    op.drop_index("ix_purchase_orders_tenant_status", table_name="purchase_orders")
    op.drop_index("ix_purchase_orders_tenant_partner", table_name="purchase_orders")
    op.drop_index(op.f("ix_purchase_orders_tenant_id"), table_name="purchase_orders")
    op.drop_index("ix_purchase_orders_tenant_date", table_name="purchase_orders")
    op.drop_table("purchase_orders")
