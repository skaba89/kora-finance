"""Budgets d'achat, engagements et règles d'approbation datées (L04).

- ``purchase_budgets`` : enveloppe HT par exercice, à laquelle se rattachent les bons
  de commande (clé étrangère composite : budget et bon du même exercice) ;
- ``purchase_approval_rules`` : seuil de double validation et seuil d'alerte
  budgétaire, en versions datées **jamais modifiées** (déclencheur) ;
- ``purchase_orders.budget_id`` et ``over_budget`` : budget engagé et approbation
  au-delà du disponible, justifiée par un commentaire (contrainte) ;
- le déclencheur des bons (0060) fige désormais aussi le budget après soumission et
  l'indicateur de dépassement avec la décision.

Révision : 0061
Parente  : 0060
Créée le : 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0061"
down_revision: str | None = "0060"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _order_protect(*, with_budget: bool) -> str:
    """Corps de kora_purchase_order_protect : version 0060, ou 0061 avec le budget
    figé après soumission et le dépassement figé avec la décision."""
    budget_frozen = (
        "\n        OR NEW.budget_id IS DISTINCT FROM OLD.budget_id" if with_budget else ""
    )
    overrun_frozen = (
        "\n        OR NEW.over_budget IS DISTINCT FROM OLD.over_budget" if with_budget else ""
    )
    return f"""
CREATE OR REPLACE FUNCTION kora_purchase_order_protect() RETURNS trigger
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
        OR NEW.submitted_at IS DISTINCT FROM OLD.submitted_at{budget_frozen} THEN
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
        OR NEW.self_approved IS DISTINCT FROM OLD.self_approved{overrun_frozen}
    ) THEN
        RAISE EXCEPTION 'Bon de commande % : décision figée', OLD.id
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END
$$
"""


# Versions de règles : ajout seulement. La suppression n'est admise que par la
# cascade de la suppression du dossier (déclencheur de clé étrangère : profondeur > 1).
_RULES_APPEND_ONLY = """
CREATE FUNCTION kora_purchase_approval_rule_append_only() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' AND pg_trigger_depth() > 1 THEN
        RETURN OLD;
    END IF;
    RAISE EXCEPTION 'Règle d''approbation % : version datée, % interdit', OLD.id, TG_OP
        USING ERRCODE = 'integrity_constraint_violation';
END
$$
"""


def upgrade() -> None:
    op.create_table(
        "purchase_approval_rules",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("dual_approval_threshold_ttc", sa.BigInteger(), nullable=True),
        sa.Column("budget_alert_bp", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(length=3), server_default="GNF", nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "budget_alert_bp BETWEEN 1 AND 10000",
            name=op.f("ck_purchase_approval_rules_alert_bp_range"),
        ),
        sa.CheckConstraint(
            "dual_approval_threshold_ttc IS NULL OR dual_approval_threshold_ttc > 0",
            name=op.f("ck_purchase_approval_rules_threshold_positive"),
        ),
        sa.CheckConstraint(
            "length(trim(currency)) = 3",
            name=op.f("ck_purchase_approval_rules_currency_iso4217"),
        ),
        sa.CheckConstraint(
            "note IS NULL OR length(trim(note)) > 0",
            name=op.f("ck_purchase_approval_rules_note_not_blank"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_purchase_approval_rules_created_by_user_id_users"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["companies.id"],
            name=op.f("fk_purchase_approval_rules_tenant_id_companies"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_approval_rules")),
        sa.UniqueConstraint(
            "tenant_id",
            "effective_from",
            name=op.f("uq_purchase_approval_rules_tenant_id_effective_from"),
        ),
    )
    op.create_index(
        op.f("ix_purchase_approval_rules_tenant_id"),
        "purchase_approval_rules",
        ["tenant_id"],
        unique=False,
    )
    op.create_table(
        "purchase_budgets",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("fiscal_year_id", sa.Uuid(), nullable=False),
        sa.Column("label", sa.String(length=100), nullable=False),
        sa.Column("amount_ht", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(length=3), server_default="GNF", nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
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
        sa.CheckConstraint("amount_ht >= 0", name=op.f("ck_purchase_budgets_amount_non_negative")),
        sa.CheckConstraint(
            "length(trim(currency)) = 3", name=op.f("ck_purchase_budgets_currency_iso4217")
        ),
        sa.CheckConstraint(
            "length(trim(label)) > 0", name=op.f("ck_purchase_budgets_label_not_blank")
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_purchase_budgets_created_by_user_id_users"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "fiscal_year_id"],
            ["fiscal_years.tenant_id", "fiscal_years.id"],
            name=op.f("fk_purchase_budgets_tenant_id_fiscal_years"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["companies.id"],
            name=op.f("fk_purchase_budgets_tenant_id_companies"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_budgets")),
        sa.UniqueConstraint(
            "tenant_id",
            "fiscal_year_id",
            "id",
            name=op.f("uq_purchase_budgets_tenant_id_fiscal_year_id_id"),
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "fiscal_year_id",
            "label",
            name=op.f("uq_purchase_budgets_tenant_id_fiscal_year_id_label"),
        ),
        sa.UniqueConstraint("tenant_id", "id", name=op.f("uq_purchase_budgets_tenant_id_id")),
    )
    op.create_index(
        op.f("ix_purchase_budgets_tenant_id"), "purchase_budgets", ["tenant_id"], unique=False
    )
    op.add_column("purchase_orders", sa.Column("budget_id", sa.Uuid(), nullable=True))
    op.add_column(
        "purchase_orders",
        sa.Column("over_budget", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.create_index(
        "ix_purchase_orders_tenant_budget",
        "purchase_orders",
        ["tenant_id", "budget_id"],
        unique=False,
    )
    op.create_foreign_key(
        op.f("fk_purchase_orders_tenant_id_purchase_budgets"),
        "purchase_orders",
        "purchase_budgets",
        ["tenant_id", "fiscal_year_id", "budget_id"],
        ["tenant_id", "fiscal_year_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        op.f("ck_purchase_orders_over_budget_justified"),
        "purchase_orders",
        "NOT over_budget OR (status IN ('APPROVED', 'CANCELLED')"
        " AND budget_id IS NOT NULL"
        " AND length(trim(coalesce(decision_comment, ''))) > 0)",
    )

    for table in ("purchase_budgets", "purchase_approval_rules"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} "
            "USING (tenant_id = kora_current_tenant()) "
            "WITH CHECK (tenant_id = kora_current_tenant())"
        )

    op.execute(_RULES_APPEND_ONLY)
    op.execute(
        "CREATE TRIGGER purchase_approval_rules_append_only "
        "BEFORE UPDATE OR DELETE ON purchase_approval_rules "
        "FOR EACH ROW EXECUTE FUNCTION kora_purchase_approval_rule_append_only()"
    )
    op.execute(_order_protect(with_budget=True))


def downgrade() -> None:
    op.execute(_order_protect(with_budget=False))
    op.execute(
        "DROP TRIGGER IF EXISTS purchase_approval_rules_append_only ON purchase_approval_rules"
    )
    op.execute("DROP FUNCTION IF EXISTS kora_purchase_approval_rule_append_only()")
    op.drop_constraint(
        op.f("ck_purchase_orders_over_budget_justified"), "purchase_orders", type_="check"
    )
    op.drop_constraint(
        op.f("fk_purchase_orders_tenant_id_purchase_budgets"),
        "purchase_orders",
        type_="foreignkey",
    )
    op.drop_index("ix_purchase_orders_tenant_budget", table_name="purchase_orders")
    op.drop_column("purchase_orders", "over_budget")
    op.drop_column("purchase_orders", "budget_id")
    op.drop_index(op.f("ix_purchase_budgets_tenant_id"), table_name="purchase_budgets")
    op.drop_table("purchase_budgets")
    op.drop_index(
        op.f("ix_purchase_approval_rules_tenant_id"), table_name="purchase_approval_rules"
    )
    op.drop_table("purchase_approval_rules")
