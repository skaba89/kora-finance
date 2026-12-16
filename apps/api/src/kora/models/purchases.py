"""Achats : factures et avoirs fournisseurs d'un dossier (Phase 4F).

Miroir du module ventes (Phases 4B/4C/4E) appliqué aux dépenses : une facture
fournisseur (`PurchaseDocument`, `doc_kind = 'supplier_invoice'`) suit le cycle
brouillon libre (jamais numéroté, modifiable, supprimable) → émission définitive
(numéro consommé, mentions figées, TVA récupérable datée) → annulation par avoir
fournisseur. La numérotation partage le compteur `DocumentSequence` du module
ventes (verrou FOR UPDATE, incrément dans la même transaction, compteur restauré
par le ROLLBACK) : la garantie « sans trou » est la même pour les achats que
pour les ventes.

Le règlement (`PurchasePayment`) est un décaissement affecté à une ou plusieurs
factures fournisseurs émises du même tier (affectations `PurchasePaymentAllocation`
— le lettrage commercial fournisseurs) : montant = somme des affectations, jamais
d'excédent sur le solde restant dû, calculé en lecture (TTC moins affectations
moins avoirs partiels émis).

La comptabilisation (`purchase_documents.entry_id`, `purchase_payments.entry_id`)
est un acte explicite du comptable (`entries:post`) : écriture du journal des
achats AC (débit du compte de charge au HT, débit de la TVA récupérable de chaque
taux, crédit du compte de tiers au TTC) et du journal de trésorerie selon le
mode de décaissement (571 caisse / 521 banque / MM) débité au crédit du compte
de tiers. Elle n'est jamais automatique : aucune émission ni aucun règlement
n'écrit en comptabilité.
"""

import uuid
from datetime import date, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from kora.db.base import Base
from kora.models.common import created_at_column, updated_at_column, uuid_pk
from kora.models.sales import MAX_LINES_PER_DOCUMENT


class PurchaseDocKind(StrEnum):
    """Type d'un document d'achat : la facture reçue du fournisseur, ou l'avoir
    qu'il accorde (remise accordée après facturation, retour de marchandises).
    L'avoir annulateur porte une référence à la facture qu'il annule."""

    SUPPLIER_INVOICE = "supplier_invoice"
    SUPPLIER_CREDIT_NOTE = "supplier_credit_note"


class PurchaseDocStatus(StrEnum):
    DRAFT = "DRAFT"
    ISSUED = "ISSUED"  # facture ou avoir fournisseur enregistré : numéro définitif
    CANCELLED = "CANCELLED"  # facture fournisseur annulée (par avoir ou correction)


STATUSES_BY_KIND: dict[PurchaseDocKind, frozenset[PurchaseDocStatus]] = {
    PurchaseDocKind.SUPPLIER_INVOICE: frozenset(
        {PurchaseDocStatus.DRAFT, PurchaseDocStatus.ISSUED, PurchaseDocStatus.CANCELLED}
    ),
    PurchaseDocKind.SUPPLIER_CREDIT_NOTE: frozenset(
        {PurchaseDocStatus.DRAFT, PurchaseDocStatus.ISSUED}
    ),
}


class PurchaseDocument(Base):
    """En-tête d'un document d'achat. Les mentions du fournisseur (NIU/NCC, RCCM,
    adresse) et du dossier émetteur (NIF, adresse) sont figées à l'émission dans
    `partner_snapshot` et `issuer_snapshot` : le document enregistré reste fidèle
    même si les fiches changent ensuite — même règle dure qu'en ventes (l'émission
    refuse de naître sans les mentions obligatoires du fournisseur). `reference`
    porte le numéro imprimé sur la facture du fournisseur (pièce justificative du
    classeur d'achats) ; la numérotation interne Kora reste sans trou."""

    __tablename__ = "purchase_documents"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    doc_kind: Mapped[str] = mapped_column(String(24))
    fiscal_year_id: Mapped[uuid.UUID]
    status: Mapped[str] = mapped_column(String(16), server_default=PurchaseDocStatus.DRAFT.value)
    # NULL en brouillon ; attribué à l'émission, jamais réutilisé (index partiel).
    number: Mapped[int | None] = mapped_column(Integer)
    issued_on: Mapped[date | None] = mapped_column(Date)
    due_on: Mapped[date | None] = mapped_column(Date)
    partner_id: Mapped[uuid.UUID]
    # Numéro figurant sur la facture du fournisseur (traçabilité pièce à pièce).
    reference: Mapped[str | None] = mapped_column(String(100))
    partner_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    issuer_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    currency: Mapped[str] = mapped_column(String(3), server_default="GNF")
    total_ht: Mapped[int] = mapped_column(BigInteger, server_default="0")
    total_tax: Mapped[int] = mapped_column(BigInteger, server_default="0")
    total_ttc: Mapped[int] = mapped_column(BigInteger, server_default="0")
    notes: Mapped[str | None] = mapped_column(Text)
    # Facture d'origine d'un avoir fournisseur.
    origin_document_id: Mapped[uuid.UUID | None]
    # Avoir annulant totalement une facture fournisseur (unique : une facture ne
    # peut être annulée qu'une fois, par un seul avoir de contrepassation totale).
    reverses_document_id: Mapped[uuid.UUID | None] = mapped_column(unique=True)
    # Écriture validée qui porte le document en comptabilité : NULL tant que le
    # comptable n'a pas comptabilisé — jamais automatique (acte explicite).
    entry_id: Mapped[uuid.UUID | None]
    # Bon de commande approuvé dont la facture est issue (L03) ; NULL sinon.
    purchase_order_id: Mapped[uuid.UUID | None]
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    issued_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()

    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        CheckConstraint(
            "(doc_kind, status) IN (('supplier_invoice','DRAFT'), ('supplier_invoice','ISSUED'),"
            " ('supplier_invoice','CANCELLED'), ('supplier_credit_note','DRAFT'),"
            " ('supplier_credit_note','ISSUED'))",
            name="kind_status_valid",
        ),
        # Un document émis porte son numéro et sa date ; un brouillon n'en porte pas.
        CheckConstraint(
            "(status = 'DRAFT' AND number IS NULL AND issued_on IS NULL)"
            " OR (status <> 'DRAFT' AND number IS NOT NULL AND issued_on IS NOT NULL)",
            name="number_follows_emission",
        ),
        CheckConstraint(
            "total_ht >= 0 AND total_tax >= 0 AND total_ttc >= 0", name="totals_non_negative"
        ),
        CheckConstraint("length(trim(currency)) = 3", name="currency_iso4217"),
        CheckConstraint("notes IS NULL OR length(trim(notes)) > 0", name="notes_not_blank"),
        CheckConstraint(
            "reference IS NULL OR length(trim(reference)) > 0", name="reference_not_blank"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "fiscal_year_id"],
            ["fiscal_years.tenant_id", "fiscal_years.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "partner_id"],
            ["partners.tenant_id", "partners.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(["tenant_id"], ["companies.id"], ondelete="CASCADE"),
        ForeignKeyConstraint(["created_by_user_id"], ["users.id"]),
        ForeignKeyConstraint(["issued_by_user_id"], ["users.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "origin_document_id"],
            ["purchase_documents.tenant_id", "purchase_documents.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "reverses_document_id"],
            ["purchase_documents.tenant_id", "purchase_documents.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "entry_id"],
            ["journal_entries.tenant_id", "journal_entries.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "purchase_order_id"],
            ["purchase_orders.tenant_id", "purchase_orders.id"],
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "purchase_order_id IS NULL OR doc_kind = 'supplier_invoice'",
            name="order_only_on_invoice",
        ),
        Index("ix_purchase_documents_tenant_order", "tenant_id", "purchase_order_id"),
        Index("ix_purchase_documents_tenant_kind", "tenant_id", "doc_kind"),
        Index("ix_purchase_documents_tenant_status", "tenant_id", "status"),
        Index("ix_purchase_documents_tenant_partner", "tenant_id", "partner_id"),
        Index("ix_purchase_documents_tenant_date", "tenant_id", "issued_on"),
        # Unicité du numéro par type et exercice (deuxième barrière derrière le
        # verrou du compteur) — uniquement pour les documents émis.
        Index(
            "uq_purchase_documents_number",
            "tenant_id",
            "doc_kind",
            "fiscal_year_id",
            "number",
            unique=True,
            postgresql_where=text("number IS NOT NULL"),
        ),
    )


class PurchaseDocumentLine(Base):
    """Ligne d'un document d'achat : désignation, quantité (millièmes), prix
    unitaire HT, remise en points de base et taux de TVA figé à l'émission (le
    taux daté porte son compte de TVA récupérable — 4452 par défaut). Les
    montants sont recalculés par le service à chaque mutation — jamais saisis."""

    __tablename__ = "purchase_document_lines"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    document_id: Mapped[uuid.UUID]
    line_no: Mapped[int] = mapped_column(SmallInteger)
    label: Mapped[str] = mapped_column(String(200))
    quantity: Mapped[int] = mapped_column(BigInteger)  # en millièmes
    unit_price_ht: Mapped[int] = mapped_column(BigInteger)  # unités mineures
    discount_bp: Mapped[int] = mapped_column(Integer, server_default="0")
    # FK simple : le service scoping toujours par (tenant_id, id) et la RLS de
    # tax_rates (migration 0003) complète l'isolation côté base.
    tax_rate_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("tax_rates.id", ondelete="RESTRICT")
    )
    # Taux figé en points de base à l'émission (1800 = 18 %) ; NULL = exonéré.
    tax_bp_snapshot: Mapped[int | None]
    line_ht: Mapped[int] = mapped_column(BigInteger, server_default="0")
    line_tax: Mapped[int] = mapped_column(BigInteger, server_default="0")
    line_ttc: Mapped[int] = mapped_column(BigInteger, server_default="0")
    # L'exonération est une décision documentée (article du CGI guinéen…).
    tax_exempt_reason: Mapped[str | None] = mapped_column(String(200))

    __table_args__ = (
        UniqueConstraint("tenant_id", "document_id", "line_no"),
        CheckConstraint(f"line_no BETWEEN 1 AND {MAX_LINES_PER_DOCUMENT}", name="line_no_range"),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("unit_price_ht >= 0", name="unit_price_non_negative"),
        CheckConstraint("discount_bp BETWEEN 0 AND 10000", name="discount_bp_range"),
        CheckConstraint("length(trim(label)) > 0", name="label_not_blank"),
        CheckConstraint(
            "tax_exempt_reason IS NULL OR length(trim(tax_exempt_reason)) > 0",
            name="tax_exempt_reason_not_blank",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "document_id"],
            ["purchase_documents.tenant_id", "purchase_documents.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(["tenant_id"], ["companies.id"], ondelete="CASCADE"),
        Index("ix_purchase_document_lines_tenant_document", "tenant_id", "document_id"),
    )


class PurchasePayment(Base):
    """Décaissement versé à un fournisseur (Phase 4F, avances au lot B-3) : un
    règlement d'un montant strictement positif, affecté à une ou plusieurs
    factures fournisseurs émises du même tier (affectations
    `PurchasePaymentAllocation` — le lettrage commercial fournisseurs). Le
    montant du règlement est au moins la somme de ses affectations : le service
    contrôle chaque affectation sous verrou FOR UPDATE de la facture (jamais
    au-delà du solde restant dû) ; la différence entre le montant et les
    affectations est le **reste non affecté** — avance versée sans facture ou
    trop-versé sur une facture — remboursable et affectable ultérieurement
    (lot B-3), jamais comptabilisé comme un décaissement lettré.

    Le règlement est immuable après création : une erreur se corrige en
    supprimant le règlement (journalisé) puis en le re-saisissant — une fois
    comptabilisé, la suppression exige d'abord la contre-passation de son
    écriture (permission `entries:post`) et le départ des remboursements
    comptabilisés."""

    __tablename__ = "purchase_payments"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    # Exercice de la date de décaissement : fixé par le service à partir de
    # paid_on (l'exercice doit être ouvert — même règle que les documents).
    fiscal_year_id: Mapped[uuid.UUID]
    paid_on: Mapped[date] = mapped_column(Date)
    method: Mapped[str] = mapped_column(String(16))
    reference: Mapped[str | None] = mapped_column(String(100))
    notes: Mapped[str | None] = mapped_column(Text)
    # Somme des affectations, en unités mineures (jamais saisi par l'appelant).
    amount: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3), server_default="GNF")
    partner_id: Mapped[uuid.UUID]
    # Écriture validée qui porte le décaissement en comptabilité : NULL tant que
    # non comptabilisé — jamais automatique (acte explicite).
    entry_id: Mapped[uuid.UUID | None]
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()

    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        CheckConstraint(
            "method IN ('CASH', 'BANK_TRANSFER', 'MOBILE_MONEY', 'CHECK', 'CARD', 'OTHER')",
            name="method_valid",
        ),
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint("length(trim(currency)) = 3", name="currency_iso4217"),
        CheckConstraint(
            "reference IS NULL OR length(trim(reference)) > 0", name="reference_not_blank"
        ),
        CheckConstraint("notes IS NULL OR length(trim(notes)) > 0", name="notes_not_blank"),
        ForeignKeyConstraint(
            ["tenant_id", "fiscal_year_id"],
            ["fiscal_years.tenant_id", "fiscal_years.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "partner_id"],
            ["partners.tenant_id", "partners.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(["tenant_id"], ["companies.id"], ondelete="CASCADE"),
        ForeignKeyConstraint(["created_by_user_id"], ["users.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "entry_id"],
            ["journal_entries.tenant_id", "journal_entries.id"],
            ondelete="RESTRICT",
        ),
        Index("ix_purchase_payments_tenant_partner", "tenant_id", "partner_id"),
        Index("ix_purchase_payments_tenant_date", "tenant_id", "paid_on"),
    )


class PurchasePaymentAllocation(Base):
    """Affectation d'un décaissement à une facture fournisseur (lettrage
    commercial fournisseurs) : le lien qui porte le solde restant dû. Un
    règlement ne s'affecte qu'une fois à une même facture (unicité), et jamais
    au-delà de son solde (contrôle du service, sous verrou FOR UPDATE de la
    facture — deux règlements concurrents ne peuvent pas excéder le TTC
    ensemble)."""

    __tablename__ = "purchase_payment_allocations"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    payment_id: Mapped[uuid.UUID]
    document_id: Mapped[uuid.UUID]
    amount: Mapped[int] = mapped_column(BigInteger)
    # Écriture qui couvre cette affectation en comptabilité : celle du règlement
    # (postée avec lui) ou le transfert d'avance (débit 401x, crédit 4091) quand
    # l'affectation ultérieure arrive après comptabilisation — NULL tant que non
    # couverte.
    entry_id: Mapped[uuid.UUID | None]

    __table_args__ = (
        UniqueConstraint("payment_id", "document_id"),
        CheckConstraint("amount > 0", name="amount_positive"),
        ForeignKeyConstraint(
            ["tenant_id", "entry_id"],
            ["journal_entries.tenant_id", "journal_entries.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "payment_id"],
            ["purchase_payments.tenant_id", "purchase_payments.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "document_id"],
            ["purchase_documents.tenant_id", "purchase_documents.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(["tenant_id"], ["companies.id"], ondelete="CASCADE"),
        Index("ix_purchase_payment_allocations_tenant_document", "tenant_id", "document_id"),
        Index("ix_purchase_payment_allocations_tenant_payment", "tenant_id", "payment_id"),
    )


class PurchaseRefund(Base):
    """Remboursement reçu d'un fournisseur (lot B-3) : le retour d'une avance
    ou d'un trop-versé qui n'est pas lettré (le disponible au remboursement =
    montant du règlement - affectations - remboursements déjà saisis). La date
    est le fait générateur : l'exercice couvrant `refunded_on` doit être ouvert
    (même règle que les décaissements). Immuable après création — une erreur se
    corrige en supprimant le remboursement (journalisé) puis en le re-saisissant
    ; une fois comptabilisé (débit trésorerie, crédit 4091 — acte explicite,
    `entries:post`), la suppression exige d'abord la contre-passation de son
    écriture. La suppression du règlement porteur est refusée tant qu'un de ses
    remboursements reste comptabilisé."""

    __tablename__ = "purchase_refunds"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    payment_id: Mapped[uuid.UUID]
    # Exercice de la date de remboursement : fixé par le service à partir de
    # refunded_on (l'exercice doit être ouvert — même règle que les décaissements).
    fiscal_year_id: Mapped[uuid.UUID]
    refunded_on: Mapped[date] = mapped_column(Date)
    method: Mapped[str] = mapped_column(String(16))
    reference: Mapped[str | None] = mapped_column(String(100))
    notes: Mapped[str | None] = mapped_column(Text)
    amount: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3), server_default="GNF")
    # Écriture validée qui porte le remboursement en comptabilité : NULL tant
    # que non comptabilisé — jamais automatique (acte explicite du comptable).
    entry_id: Mapped[uuid.UUID | None]
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()

    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        CheckConstraint(
            "method IN ('CASH', 'BANK_TRANSFER', 'MOBILE_MONEY', 'CHECK', 'CARD', 'OTHER')",
            name="method_valid",
        ),
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint("length(trim(currency)) = 3", name="currency_iso4217"),
        CheckConstraint(
            "reference IS NULL OR length(trim(reference)) > 0", name="reference_not_blank"
        ),
        CheckConstraint("notes IS NULL OR length(trim(notes)) > 0", name="notes_not_blank"),
        ForeignKeyConstraint(
            ["tenant_id", "payment_id"],
            ["purchase_payments.tenant_id", "purchase_payments.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "fiscal_year_id"],
            ["fiscal_years.tenant_id", "fiscal_years.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(["tenant_id"], ["companies.id"], ondelete="CASCADE"),
        ForeignKeyConstraint(["created_by_user_id"], ["users.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "entry_id"],
            ["journal_entries.tenant_id", "journal_entries.id"],
            ondelete="RESTRICT",
        ),
        Index("ix_purchase_refunds_tenant_payment", "tenant_id", "payment_id"),
        Index("ix_purchase_refunds_tenant_date", "tenant_id", "refunded_on"),
    )


class PurchaseOrderStatus(StrEnum):
    """Cycle d'un bon de commande (L03) : brouillon libre → soumis (numéroté) →
    approuvé ou refusé ; un bon soumis ou approuvé peut être annulé (motif)."""

    DRAFT = "DRAFT"
    SUBMITTED = "SUBMITTED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


PURCHASE_ORDER_SEQUENCE_KIND = "purchase_order"


class PurchaseBudget(Base):
    """Budget d'achat d'un exercice (L04) : enveloppe HT à laquelle se rattachent
    les bons de commande. Un bon approuvé l'engage ; le budget ne produit aucune
    écriture comptable. Montant modifiable (audité) ; suppression refusée par la
    base tant qu'un bon s'y rattache. Montants HT : à valider par un
    expert-comptable guinéen (TVA récupérable ou non selon le dossier)."""

    __tablename__ = "purchase_budgets"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    fiscal_year_id: Mapped[uuid.UUID]
    label: Mapped[str] = mapped_column(String(100))
    amount_ht: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3), server_default="GNF")
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()

    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        # Cible de la clé étrangère des bons : budget et bon du même exercice.
        UniqueConstraint("tenant_id", "fiscal_year_id", "id"),
        UniqueConstraint("tenant_id", "fiscal_year_id", "label"),
        CheckConstraint("amount_ht >= 0", name="amount_non_negative"),
        CheckConstraint("length(trim(label)) > 0", name="label_not_blank"),
        CheckConstraint("length(trim(currency)) = 3", name="currency_iso4217"),
        ForeignKeyConstraint(
            ["tenant_id", "fiscal_year_id"],
            ["fiscal_years.tenant_id", "fiscal_years.id"],
            ondelete="CASCADE",
        ),
    )


class PurchaseApprovalRule(Base):
    """Règles d'approbation des bons de commande (L04), datées et versionnées :
    une nouvelle version s'ajoute, aucune n'est modifiée ni supprimée (déclencheur,
    migration 0061). La version qui fait foi est la plus récente dont la date
    d'effet précède ou égale la date du bon.

    - `dual_approval_threshold_ttc` : au-delà (inclus), l'auto-validation est
      refusée, même si aucune autre personne habilitée n'existe ;
    - `budget_alert_bp` : seuil d'alerte de consommation d'un budget (8000 = 80 %).

    Valeurs à valider par un expert-comptable guinéen."""

    __tablename__ = "purchase_approval_rules"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    effective_from: Mapped[date] = mapped_column(Date)
    dual_approval_threshold_ttc: Mapped[int | None] = mapped_column(BigInteger)
    budget_alert_bp: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), server_default="GNF")
    note: Mapped[str | None] = mapped_column(Text)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        UniqueConstraint("tenant_id", "effective_from"),
        CheckConstraint(
            "dual_approval_threshold_ttc IS NULL OR dual_approval_threshold_ttc > 0",
            name="threshold_positive",
        ),
        CheckConstraint("budget_alert_bp BETWEEN 1 AND 10000", name="alert_bp_range"),
        CheckConstraint("length(trim(currency)) = 3", name="currency_iso4217"),
        CheckConstraint("note IS NULL OR length(trim(note)) > 0", name="note_not_blank"),
    )


class PurchaseOrder(Base):
    """Bon de commande fournisseur (L03) : engagement d'achat soumis à approbation,
    avant toute facture. Il n'écrit jamais en comptabilité ; une fois approuvé, il
    devient une ou plusieurs factures fournisseurs en brouillon (rattachées par
    `purchase_documents.purchase_order_id`). Le numéro (BC) est attribué à la
    soumission par le compteur verrouillé partagé avec les ventes et les achats.
    Les montants dérivent des lignes, recalculés par le service à chaque mutation."""

    __tablename__ = "purchase_orders"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    fiscal_year_id: Mapped[uuid.UUID]
    status: Mapped[str] = mapped_column(String(16), server_default=PurchaseOrderStatus.DRAFT.value)
    number: Mapped[int | None] = mapped_column(Integer)
    partner_id: Mapped[uuid.UUID]
    order_date: Mapped[date] = mapped_column(Date)
    expected_on: Mapped[date | None] = mapped_column(Date)
    reference: Mapped[str | None] = mapped_column(String(100))
    notes: Mapped[str | None] = mapped_column(Text)
    currency: Mapped[str] = mapped_column(String(3), server_default="GNF")
    total_ht: Mapped[int] = mapped_column(BigInteger, server_default="0")
    total_tax: Mapped[int] = mapped_column(BigInteger, server_default="0")
    total_ttc: Mapped[int] = mapped_column(BigInteger, server_default="0")
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    submitted_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Motif obligatoire d'un refus ; commentaire facultatif d'une approbation.
    decision_comment: Mapped[str | None] = mapped_column(Text)
    # Approbation par la personne qui a soumis, admise seulement quand aucune autre
    # personne du dossier ne peut approuver ; tracée ici et dans l'audit.
    self_approved: Mapped[bool] = mapped_column(server_default=text("false"))
    cancelled_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_reason: Mapped[str | None] = mapped_column(Text)
    # Budget d'achat engagé par le bon (L04), du même exercice (clé étrangère).
    budget_id: Mapped[uuid.UUID | None]
    # Approuvé au-delà du budget disponible : justification obligatoire.
    over_budget: Mapped[bool] = mapped_column(server_default=text("false"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()

    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        CheckConstraint(
            "NOT over_budget OR (status IN ('APPROVED', 'CANCELLED')"
            " AND budget_id IS NOT NULL"
            " AND length(trim(coalesce(decision_comment, ''))) > 0)",
            name="over_budget_justified",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "fiscal_year_id", "budget_id"],
            [
                "purchase_budgets.tenant_id",
                "purchase_budgets.fiscal_year_id",
                "purchase_budgets.id",
            ],
            ondelete="RESTRICT",
        ),
        Index("ix_purchase_orders_tenant_budget", "tenant_id", "budget_id"),
        CheckConstraint(
            "status IN ('DRAFT', 'SUBMITTED', 'APPROVED', 'REJECTED', 'CANCELLED')",
            name="status_valid",
        ),
        CheckConstraint(
            "(status = 'DRAFT' AND number IS NULL AND submitted_at IS NULL)"
            " OR (status <> 'DRAFT' AND number IS NOT NULL AND submitted_at IS NOT NULL"
            " AND submitted_by_user_id IS NOT NULL)",
            name="number_follows_submission",
        ),
        CheckConstraint(
            "status NOT IN ('APPROVED', 'REJECTED')"
            " OR (decided_at IS NOT NULL AND decided_by_user_id IS NOT NULL)",
            name="decision_recorded",
        ),
        CheckConstraint(
            "status <> 'REJECTED' OR length(trim(coalesce(decision_comment, ''))) > 0",
            name="rejection_reason_required",
        ),
        CheckConstraint(
            "(status = 'CANCELLED') = (cancelled_at IS NOT NULL)"
            " AND (status <> 'CANCELLED' OR (cancelled_by_user_id IS NOT NULL"
            " AND length(trim(coalesce(cancel_reason, ''))) > 0))",
            name="cancellation_recorded",
        ),
        CheckConstraint(
            "NOT self_approved OR status IN ('APPROVED', 'CANCELLED')",
            name="self_approval_only_when_approved",
        ),
        CheckConstraint(
            "total_ht >= 0 AND total_tax >= 0 AND total_ttc >= 0", name="totals_non_negative"
        ),
        CheckConstraint("length(trim(currency)) = 3", name="currency_iso4217"),
        CheckConstraint("notes IS NULL OR length(trim(notes)) > 0", name="notes_not_blank"),
        CheckConstraint(
            "reference IS NULL OR length(trim(reference)) > 0", name="reference_not_blank"
        ),
        CheckConstraint(
            "expected_on IS NULL OR expected_on >= order_date", name="expected_after_order"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "fiscal_year_id"],
            ["fiscal_years.tenant_id", "fiscal_years.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "partner_id"],
            ["partners.tenant_id", "partners.id"],
            ondelete="RESTRICT",
        ),
        Index("ix_purchase_orders_tenant_status", "tenant_id", "status"),
        Index("ix_purchase_orders_tenant_partner", "tenant_id", "partner_id"),
        Index("ix_purchase_orders_tenant_date", "tenant_id", "order_date"),
        Index(
            "uq_purchase_orders_number",
            "tenant_id",
            "fiscal_year_id",
            "number",
            unique=True,
            postgresql_where=text("number IS NOT NULL"),
        ),
    )


class PurchaseOrderLine(Base):
    """Ligne d'un bon de commande : mêmes règles de calcul qu'une facture
    fournisseur (quantité en millièmes, prix HT en unités mineures, remise en
    points de base, taux de TVA daté ou motif d'exonération). Modifiable seulement
    tant que le bon est en brouillon (déclencheur, migration 0060)."""

    __tablename__ = "purchase_order_lines"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    order_id: Mapped[uuid.UUID]
    line_no: Mapped[int] = mapped_column(SmallInteger)
    label: Mapped[str] = mapped_column(String(200))
    quantity: Mapped[int] = mapped_column(BigInteger)
    unit_price_ht: Mapped[int] = mapped_column(BigInteger)
    discount_bp: Mapped[int] = mapped_column(Integer, server_default="0")
    tax_rate_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("tax_rates.id", ondelete="RESTRICT")
    )
    tax_bp_snapshot: Mapped[int | None]
    line_ht: Mapped[int] = mapped_column(BigInteger, server_default="0")
    line_tax: Mapped[int] = mapped_column(BigInteger, server_default="0")
    line_ttc: Mapped[int] = mapped_column(BigInteger, server_default="0")
    tax_exempt_reason: Mapped[str | None] = mapped_column(String(200))

    __table_args__ = (
        UniqueConstraint("tenant_id", "order_id", "line_no"),
        CheckConstraint(f"line_no BETWEEN 1 AND {MAX_LINES_PER_DOCUMENT}", name="line_no_range"),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("unit_price_ht >= 0", name="unit_price_non_negative"),
        CheckConstraint("discount_bp BETWEEN 0 AND 10000", name="discount_bp_range"),
        CheckConstraint("length(trim(label)) > 0", name="label_not_blank"),
        CheckConstraint(
            "tax_exempt_reason IS NULL OR length(trim(tax_exempt_reason)) > 0",
            name="tax_exempt_reason_not_blank",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "order_id"],
            ["purchase_orders.tenant_id", "purchase_orders.id"],
            ondelete="CASCADE",
        ),
        Index("ix_purchase_order_lines_tenant_order", "tenant_id", "order_id"),
    )
