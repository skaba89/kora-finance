"""Facturation des abonnements Kora par DSIG (C02-A) : paiements manuels uniquement.

Tables plateforme (pas de RLS, comme `demo_requests`) : elles décrivent ce que
chaque dossier client doit à DSIG, et seule l'administration plateforme y
accède, par des services testés. Aucune donnée comptable de dossier n'est lue.

- Numérotation sans trou par série et par année : compteur verrouillé par
  `INSERT ... ON CONFLICT DO UPDATE` dans la transaction d'émission.
- Paiements immuables (ni UPDATE ni DELETE) ; seul le cumul encaissé et
  l'annulation de la facture sont modifiables, par colonnes.
- Aucun encaissement en ligne : virement, espèces, chèque ou Mobile Money
  saisi avec sa référence (décision D5).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0050"
down_revision: str | None = "0049"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "subscription_billing_counters",
        sa.Column("series", sa.String(8), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("last_value", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("series", "year", name=op.f("pk_subscription_billing_counters")),
        sa.CheckConstraint("series IN ('INV', 'RCT')", name="series_valid"),
        sa.CheckConstraint("last_value > 0", name="last_value_positive"),
    )
    op.create_table(
        "subscription_invoices",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.String(32), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("offer_code", sa.String(64), nullable=True),
        sa.Column("offer_version", sa.Integer(), nullable=True),
        sa.Column("label", sa.String(200), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_months", sa.Integer(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("issue_date", sa.Date(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("currency", sa.String(3), server_default="GNF", nullable=False),
        sa.Column("amount_ht", sa.BigInteger(), nullable=False),
        sa.Column("vat_rate_bp", sa.Integer(), nullable=False),
        sa.Column("vat_amount", sa.BigInteger(), nullable=False),
        sa.Column("amount_ttc", sa.BigInteger(), nullable=False),
        sa.Column("paid_amount", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancel_reason", sa.String(500), nullable=True),
        sa.Column("cancelled_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_subscription_invoices")),
        sa.UniqueConstraint("number", name=op.f("uq_subscription_invoices_number")),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name=op.f("fk_subscription_invoices_company_id_companies"),
        ),
        sa.ForeignKeyConstraint(
            ["offer_code", "offer_version"],
            ["commercial_offer_versions.code", "commercial_offer_versions.version"],
            name=op.f("fk_subscription_invoices_offer_code_commercial_offer_versions"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_subscription_invoices_created_by_user_id_users"),
        ),
        sa.ForeignKeyConstraint(
            ["cancelled_by_user_id"],
            ["users.id"],
            name=op.f("fk_subscription_invoices_cancelled_by_user_id_users"),
        ),
        sa.CheckConstraint("length(btrim(label)) > 0", name="label_present"),
        sa.CheckConstraint("period_months BETWEEN 1 AND 36", name="period_months_valid"),
        sa.CheckConstraint("period_end > period_start", name="period_ordered"),
        sa.CheckConstraint("due_date >= issue_date", name="due_after_issue"),
        sa.CheckConstraint("currency = 'GNF'", name="currency_gnf"),
        sa.CheckConstraint("amount_ht > 0", name="amount_ht_positive"),
        sa.CheckConstraint("vat_rate_bp BETWEEN 0 AND 10000", name="vat_rate_valid"),
        sa.CheckConstraint("vat_amount >= 0", name="vat_amount_positive"),
        sa.CheckConstraint("amount_ttc = amount_ht + vat_amount", name="ttc_consistent"),
        sa.CheckConstraint(
            "paid_amount >= 0 AND paid_amount <= amount_ttc", name="paid_amount_bounded"
        ),
        sa.CheckConstraint("(offer_code IS NULL) = (offer_version IS NULL)", name="offer_complete"),
        sa.CheckConstraint(
            "(cancelled_at IS NULL AND cancel_reason IS NULL AND cancelled_by_user_id IS NULL)"
            " OR (cancelled_at IS NOT NULL AND cancel_reason IS NOT NULL"
            " AND cancelled_by_user_id IS NOT NULL AND paid_amount = 0)",
            name="cancellation_consistent",
        ),
    )
    op.create_index("ix_subscription_invoices_company_id", "subscription_invoices", ["company_id"])
    op.create_index("ix_subscription_invoices_due_date", "subscription_invoices", ["due_date"])
    op.create_table(
        "subscription_payments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("invoice_id", sa.Uuid(), nullable=False),
        sa.Column("receipt_number", sa.String(32), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("method", sa.String(16), nullable=False),
        sa.Column("reference", sa.String(80), nullable=True),
        sa.Column("received_on", sa.Date(), nullable=False),
        sa.Column("note", sa.String(500), nullable=True),
        sa.Column("idempotency_key", sa.String(64), nullable=False),
        sa.Column("recorded_by_user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_subscription_payments")),
        sa.UniqueConstraint("receipt_number", name=op.f("uq_subscription_payments_receipt_number")),
        sa.UniqueConstraint(
            "idempotency_key", name=op.f("uq_subscription_payments_idempotency_key")
        ),
        sa.ForeignKeyConstraint(
            ["invoice_id"],
            ["subscription_invoices.id"],
            name=op.f("fk_subscription_payments_invoice_id_subscription_invoices"),
        ),
        sa.ForeignKeyConstraint(
            ["recorded_by_user_id"],
            ["users.id"],
            name=op.f("fk_subscription_payments_recorded_by_user_id_users"),
        ),
        sa.CheckConstraint("amount > 0", name="amount_positive"),
        sa.CheckConstraint(
            "method IN ('BANK_TRANSFER', 'CASH', 'CHEQUE', 'MOBILE_MONEY')", name="method_valid"
        ),
        sa.CheckConstraint(
            "method = 'CASH' OR (reference IS NOT NULL AND length(btrim(reference)) > 0)",
            name="reference_required",
        ),
        sa.CheckConstraint("length(idempotency_key) >= 8", name="idempotency_key_length"),
    )
    op.create_index("ix_subscription_payments_invoice_id", "subscription_payments", ["invoice_id"])
    op.create_index(
        "ix_subscription_payments_received_on", "subscription_payments", ["received_on"]
    )
    # Privilèges du runtime : rien n'est supprimé ; un paiement n'est jamais modifié.
    op.execute("REVOKE ALL ON subscription_billing_counters FROM kora_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON subscription_billing_counters TO kora_app")
    op.execute("REVOKE ALL ON subscription_invoices FROM kora_app")
    op.execute("GRANT SELECT, INSERT ON subscription_invoices TO kora_app")
    op.execute(
        "GRANT UPDATE (paid_amount, cancelled_at, cancel_reason, cancelled_by_user_id) "
        "ON subscription_invoices TO kora_app"
    )
    op.execute("REVOKE ALL ON subscription_payments FROM kora_app")
    op.execute("GRANT SELECT, INSERT ON subscription_payments TO kora_app")


def downgrade() -> None:
    op.drop_table("subscription_payments")
    op.drop_table("subscription_invoices")
    op.drop_table("subscription_billing_counters")
