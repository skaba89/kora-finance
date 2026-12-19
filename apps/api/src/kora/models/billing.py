"""Facturation des abonnements Kora par DSIG (C02-A) : données plateforme.

Tables sans `tenant_id` (donc sans RLS), comme `demo_requests` : elles décrivent
la créance de DSIG sur un dossier client (`company_id`), jamais les données
comptables du dossier. Seule l'administration plateforme y accède, par
`kora.billing`. Paiements immuables ; aucune suppression par le runtime.
"""

import uuid
from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column

from kora.db.base import Base
from kora.models.common import created_at_column, uuid_pk


class PaymentMethod(StrEnum):
    BANK_TRANSFER = "BANK_TRANSFER"
    CASH = "CASH"
    CHEQUE = "CHEQUE"
    MOBILE_MONEY = "MOBILE_MONEY"


class BillingCounter(Base):
    """Compteur de numérotation sans trou des factures d'abonnement, par série et par année."""

    __tablename__ = "subscription_billing_counters"

    series: Mapped[str] = mapped_column(String(8), primary_key=True)
    year: Mapped[int] = mapped_column(Integer, primary_key=True)
    last_value: Mapped[int] = mapped_column(Integer)

    __table_args__ = (
        CheckConstraint("series IN ('INV', 'RCT')", name="series_valid"),
        CheckConstraint("last_value > 0", name="last_value_positive"),
    )


class SubscriptionInvoice(Base):
    """Facture d'abonnement émise par la plateforme à un dossier : offre, période, montants HT,
    TVA et TTC, annulation tracée."""

    __tablename__ = "subscription_invoices"

    id: Mapped[uuid.UUID] = uuid_pk()
    number: Mapped[str] = mapped_column(String(32), unique=True)
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id"), index=True)
    offer_code: Mapped[str | None] = mapped_column(String(64))
    offer_version: Mapped[int | None] = mapped_column(Integer)
    label: Mapped[str] = mapped_column(String(200))
    period_start: Mapped[date] = mapped_column(Date)
    period_months: Mapped[int] = mapped_column(Integer)
    period_end: Mapped[date] = mapped_column(Date)
    issue_date: Mapped[date] = mapped_column(Date)
    due_date: Mapped[date] = mapped_column(Date, index=True)
    currency: Mapped[str] = mapped_column(String(3), server_default="GNF")
    amount_ht: Mapped[int] = mapped_column(BigInteger)
    vat_rate_bp: Mapped[int] = mapped_column(Integer)
    vat_amount: Mapped[int] = mapped_column(BigInteger)
    amount_ttc: Mapped[int] = mapped_column(BigInteger)
    paid_amount: Mapped[int] = mapped_column(BigInteger, server_default="0", default=0)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_reason: Mapped[str | None] = mapped_column(String(500))
    cancelled_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        ForeignKeyConstraint(
            ["offer_code", "offer_version"],
            ["commercial_offer_versions.code", "commercial_offer_versions.version"],
        ),
        CheckConstraint("length(btrim(label)) > 0", name="label_present"),
        CheckConstraint("period_months BETWEEN 1 AND 36", name="period_months_valid"),
        CheckConstraint("period_end > period_start", name="period_ordered"),
        CheckConstraint("due_date >= issue_date", name="due_after_issue"),
        CheckConstraint("currency = 'GNF'", name="currency_gnf"),
        CheckConstraint("amount_ht > 0", name="amount_ht_positive"),
        CheckConstraint("vat_rate_bp BETWEEN 0 AND 10000", name="vat_rate_valid"),
        CheckConstraint("vat_amount >= 0", name="vat_amount_positive"),
        CheckConstraint("amount_ttc = amount_ht + vat_amount", name="ttc_consistent"),
        CheckConstraint(
            "paid_amount >= 0 AND paid_amount <= amount_ttc", name="paid_amount_bounded"
        ),
        CheckConstraint("(offer_code IS NULL) = (offer_version IS NULL)", name="offer_complete"),
        CheckConstraint(
            "(cancelled_at IS NULL AND cancel_reason IS NULL AND cancelled_by_user_id IS NULL)"
            " OR (cancelled_at IS NOT NULL AND cancel_reason IS NOT NULL"
            " AND cancelled_by_user_id IS NOT NULL AND paid_amount = 0)",
            name="cancellation_consistent",
        ),
    )


class SubscriptionPayment(Base):
    """Règlement enregistré d'une facture d'abonnement, idempotent, avec numéro de reçu."""

    __tablename__ = "subscription_payments"

    id: Mapped[uuid.UUID] = uuid_pk()
    invoice_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("subscription_invoices.id"), index=True
    )
    receipt_number: Mapped[str] = mapped_column(String(32), unique=True)
    amount: Mapped[int] = mapped_column(BigInteger)
    method: Mapped[str] = mapped_column(String(16))
    reference: Mapped[str | None] = mapped_column(String(80))
    received_on: Mapped[date] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(String(500))
    idempotency_key: Mapped[str] = mapped_column(String(64), unique=True)
    recorded_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        Index("ix_subscription_payments_received_on", "received_on"),
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint(
            "method IN ('BANK_TRANSFER', 'CASH', 'CHEQUE', 'MOBILE_MONEY')", name="method_valid"
        ),
        CheckConstraint(
            "method = 'CASH' OR (reference IS NOT NULL AND length(btrim(reference)) > 0)",
            name="reference_required",
        ),
        CheckConstraint("length(idempotency_key) >= 8", name="idempotency_key_length"),
    )
