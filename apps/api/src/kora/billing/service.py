"""Facturation des abonnements Kora par DSIG (C02-A), paiements manuels uniquement.

Réservé à l'administration plateforme, hors de tout contexte de dossier. Aucune
écriture comptable n'est produite dans un dossier client ; aucun encaissement en
ligne n'est déclenché (décision D5) : un paiement est la saisie d'un règlement
déjà reçu (virement, espèces, chèque, Mobile Money avec sa référence).

Règles :
- numéros de facture `KF-AAAA-NNNNNN` et de reçu `RC-AAAA-NNNNNN` sans trou, par
  année ; compteur incrémenté dans la transaction d'émission ;
- taux de TVA toujours explicite (points de base) : aucun taux par défaut, le
  régime de TVA de DSIG restant à confirmer ;
- un paiement ne dépasse jamais le reste dû ; une clé d'idempotence rejouée avec
  les mêmes données rend le même paiement, avec des données différentes : 409 ;
- une facture n'est annulée que sans paiement, avec un motif ; jamais supprimée.
"""

import calendar
import uuid
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from fractions import Fraction

from sqlalchemy import ColumnElement, and_, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from kora.audit.service import record_event
from kora.billing.renewal_overlap import has_overlapping_period
from kora.core.errors import BusinessRuleError, ConflictError, ForbiddenError, NotFoundError
from kora.db.tenant import current_tenant
from kora.models.billing import (
    BillingCounter,
    PaymentMethod,
    SubscriptionInvoice,
    SubscriptionPayment,
)
from kora.models.common import utcnow
from kora.models.identity import Company
from kora.models.offers import CommercialOfferVersion
from kora.tenancy.module_config import require_platform_admin

REASON_MIN_LENGTH = 10
REASON_MAX_LENGTH = 500
MAX_AMOUNT = 10**15  # garde-fou : bien au-delà de tout abonnement, sous BIGINT


class InvoiceStatus(StrEnum):
    ISSUED = "ISSUED"
    PARTIALLY_PAID = "PARTIALLY_PAID"
    PAID = "PAID"
    OVERDUE = "OVERDUE"
    CANCELLED = "CANCELLED"


@dataclass(frozen=True)
class InvoiceInput:
    company_id: uuid.UUID
    label: str
    period_start: date
    period_months: int
    issue_date: date
    due_date: date
    amount_ht: int
    vat_rate_bp: int
    offer_code: str | None = None
    offer_version: int | None = None


@dataclass(frozen=True)
class PaymentInput:
    amount: int
    method: PaymentMethod
    reference: str | None
    received_on: date
    idempotency_key: str
    note: str | None = None


@dataclass(frozen=True)
class PaymentResult:
    payment: SubscriptionPayment
    replayed: bool


@dataclass(frozen=True)
class InvoiceRow:
    invoice: SubscriptionInvoice
    company_name: str
    status: InvoiceStatus


@dataclass(frozen=True)
class InvoicePage:
    items: list[InvoiceRow]
    total: int
    limit: int
    offset: int


@dataclass(frozen=True)
class BillingMetrics:
    as_of: date
    mrr: int
    arr: int
    active_clients: int
    outstanding: int
    overdue_amount: int
    overdue_count: int
    collected_month: int
    counts: dict[InvoiceStatus, int]


def require_platform(session: Session, actor_id: uuid.UUID) -> None:
    if current_tenant(session) is not None:
        raise ForbiddenError("Contexte plateforme obligatoire.")
    require_platform_admin(session, actor_id)


def add_months(day: date, months: int) -> date:
    """Même quantième `months` mois plus tard, ramené au dernier jour si besoin."""
    index = day.month - 1 + months
    year, month = day.year + index // 12, index % 12 + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def vat_for(amount_ht: int, rate_bp: int) -> int:
    """TVA arrondie à l'unité la plus proche (demi-unité vers le haut), en entiers."""
    return (amount_ht * rate_bp + 5_000) // 10_000


def status_of(invoice: SubscriptionInvoice, as_of: date) -> InvoiceStatus:
    if invoice.cancelled_at is not None:
        return InvoiceStatus.CANCELLED
    if invoice.paid_amount >= invoice.amount_ttc:
        return InvoiceStatus.PAID
    if invoice.due_date < as_of:
        return InvoiceStatus.OVERDUE
    if invoice.paid_amount > 0:
        return InvoiceStatus.PARTIALLY_PAID
    return InvoiceStatus.ISSUED


def _status_clause(status: InvoiceStatus, as_of: date) -> ColumnElement[bool]:
    inv = SubscriptionInvoice
    live = inv.cancelled_at.is_(None)
    unpaid = inv.paid_amount < inv.amount_ttc
    clauses: dict[InvoiceStatus, ColumnElement[bool]] = {
        InvoiceStatus.CANCELLED: inv.cancelled_at.is_not(None),
        InvoiceStatus.PAID: and_(live, inv.paid_amount >= inv.amount_ttc),
        InvoiceStatus.OVERDUE: and_(live, unpaid, inv.due_date < as_of),
        InvoiceStatus.PARTIALLY_PAID: and_(
            live, unpaid, inv.paid_amount > 0, inv.due_date >= as_of
        ),
        InvoiceStatus.ISSUED: and_(live, inv.paid_amount == 0, inv.due_date >= as_of),
    }
    return clauses[status]


def _next_number(session: Session, series: str, year: int) -> int:
    """Incrément atomique : la ligne du compteur reste verrouillée jusqu'au commit.

    Deux émissions simultanées s'attendent ; un rollback libère le numéro.
    """
    statement = (
        pg_insert(BillingCounter)
        .values(series=series, year=year, last_value=1)
        .on_conflict_do_update(
            index_elements=[BillingCounter.series, BillingCounter.year],
            set_={"last_value": BillingCounter.last_value + 1},
        )
        .returning(BillingCounter.last_value)
    )
    return int(session.execute(statement).scalar_one())


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = " ".join(value.split())
    return cleaned or None


def _check_amount(amount: int) -> None:
    if type(amount) is not int or not 0 < amount <= MAX_AMOUNT:
        raise BusinessRuleError("Montant entier strictement positif requis.")


def create_invoice(
    session: Session, actor_id: uuid.UUID, data: InvoiceInput, *, ip_address: str | None = None
) -> SubscriptionInvoice:
    """Émet et numérote une facture d'abonnement ; l'appelant commit."""
    require_platform(session, actor_id)
    label = _clean(data.label)
    if not label or len(label) > 200:
        raise BusinessRuleError("Libellé requis (200 caractères au plus).")
    _check_amount(data.amount_ht)
    if type(data.vat_rate_bp) is not int or not 0 <= data.vat_rate_bp <= 10_000:
        raise BusinessRuleError("Taux de TVA entre 0 et 10 000 points de base.")
    if not 1 <= data.period_months <= 36:
        raise BusinessRuleError("Durée de période entre 1 et 36 mois.")
    if data.due_date < data.issue_date:
        raise BusinessRuleError("L'échéance ne peut précéder la date d'émission.")
    # Verrou dossier : sérialise les émissions concurrentes et le contrôle de chevauchement.
    company = session.scalars(
        select(Company).where(Company.id == data.company_id).with_for_update()
    ).one_or_none()
    if company is None:
        raise NotFoundError("Dossier introuvable.")
    if (data.offer_code is None) != (data.offer_version is None):
        raise BusinessRuleError("Offre : code et version vont ensemble.")
    if data.offer_code is not None:
        offer = session.get(CommercialOfferVersion, (data.offer_code, data.offer_version))
        if offer is None:
            raise BusinessRuleError("Version d'offre inconnue.")
    period_end = add_months(data.period_start, data.period_months)
    active = session.scalars(
        select(SubscriptionInvoice).where(
            SubscriptionInvoice.company_id == data.company_id,
            SubscriptionInvoice.cancelled_at.is_(None),
        )
    ).all()
    if has_overlapping_period(
        data.period_start,
        period_end,
        ((row.period_start, row.period_end) for row in active),
    ):
        raise ConflictError("Cette période chevauche une facture d'abonnement active.")
    vat = vat_for(data.amount_ht, data.vat_rate_bp)
    year = data.issue_date.year
    number = f"KF-{year}-{_next_number(session, 'INV', year):06d}"
    invoice = SubscriptionInvoice(
        number=number,
        company_id=data.company_id,
        offer_code=data.offer_code,
        offer_version=data.offer_version,
        label=label,
        period_start=data.period_start,
        period_months=data.period_months,
        period_end=period_end,
        issue_date=data.issue_date,
        due_date=data.due_date,
        currency="GNF",
        amount_ht=data.amount_ht,
        vat_rate_bp=data.vat_rate_bp,
        vat_amount=vat,
        amount_ttc=data.amount_ht + vat,
        paid_amount=0,
        created_by_user_id=actor_id,
    )
    session.add(invoice)
    session.flush()
    record_event(
        session,
        action="subscription_invoice.issued",
        entity_type="subscription_invoice",
        entity_id=invoice.id,
        actor_user_id=actor_id,
        ip_address=ip_address,
        payload={
            "numero": number,
            "dossier": str(data.company_id),
            "montant_ht": str(invoice.amount_ht),
            "taux_tva_pb": invoice.vat_rate_bp,
            "montant_ttc": str(invoice.amount_ttc),
        },
    )
    return invoice


def _locked_invoice(session: Session, invoice_id: uuid.UUID) -> SubscriptionInvoice:
    invoice = session.scalars(
        select(SubscriptionInvoice)
        .where(SubscriptionInvoice.id == invoice_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one_or_none()
    if invoice is None:
        raise NotFoundError("Facture introuvable.")
    return invoice


def _same_payment(existing: SubscriptionPayment, invoice_id: uuid.UUID, data: PaymentInput) -> bool:
    return (
        existing.invoice_id == invoice_id
        and existing.amount == data.amount
        and existing.method == data.method.value
        and existing.reference == _clean(data.reference)
        and existing.received_on == data.received_on
        and existing.note == _clean(data.note)
    )


def record_payment(
    session: Session,
    actor_id: uuid.UUID,
    invoice_id: uuid.UUID,
    data: PaymentInput,
    *,
    today: date,
    ip_address: str | None = None,
) -> PaymentResult:
    """Enregistre un règlement reçu hors ligne et numérote son reçu ; l'appelant commit."""
    require_platform(session, actor_id)
    _check_amount(data.amount)
    key = data.idempotency_key.strip()
    if not 8 <= len(key) <= 64:
        raise BusinessRuleError("Clé d'idempotence de 8 à 64 caractères requise.")
    reference = _clean(data.reference)
    if data.method is not PaymentMethod.CASH and not reference:
        raise BusinessRuleError("Référence requise pour un virement, un chèque ou Mobile Money.")
    if reference is not None and len(reference) > 80:
        raise BusinessRuleError("Référence trop longue (80 caractères au plus).")
    note = _clean(data.note)
    if note is not None and len(note) > 500:
        raise BusinessRuleError("Note trop longue (500 caractères au plus).")
    if data.received_on > today:
        raise BusinessRuleError("Un paiement ne peut pas être daté dans le futur.")

    invoice = _locked_invoice(session, invoice_id)
    existing = session.scalar(
        select(SubscriptionPayment).where(SubscriptionPayment.idempotency_key == key)
    )
    if existing is not None:
        if _same_payment(existing, invoice.id, data):
            return PaymentResult(existing, replayed=True)
        raise ConflictError("Clé d'idempotence déjà utilisée pour un autre paiement.")
    if invoice.cancelled_at is not None:
        raise BusinessRuleError("Facture annulée : aucun paiement possible.")
    remaining = invoice.amount_ttc - invoice.paid_amount
    if remaining == 0:
        raise BusinessRuleError("Facture déjà soldée.")
    if data.amount > remaining:
        raise BusinessRuleError(
            f"Le paiement dépasse le reste dû ({remaining} GNF) : aucun trop-perçu n'est saisi."
        )
    if data.received_on < invoice.issue_date:
        raise BusinessRuleError("Un paiement ne peut précéder l'émission de la facture.")

    year = data.received_on.year
    receipt = f"RC-{year}-{_next_number(session, 'RCT', year):06d}"
    payment = SubscriptionPayment(
        invoice_id=invoice.id,
        receipt_number=receipt,
        amount=data.amount,
        method=data.method.value,
        reference=reference,
        received_on=data.received_on,
        note=note,
        idempotency_key=key,
        recorded_by_user_id=actor_id,
    )
    session.add(payment)
    invoice.paid_amount += data.amount
    try:
        session.flush()
    except IntegrityError as exc:
        # Même clé envoyée en parallèle pour une autre facture : l'unicité tranche.
        session.rollback()
        raise ConflictError("Clé d'idempotence déjà utilisée pour un autre paiement.") from exc
    record_event(
        session,
        action="subscription_payment.recorded",
        entity_type="subscription_payment",
        entity_id=payment.id,
        actor_user_id=actor_id,
        ip_address=ip_address,
        payload={
            "facture": invoice.number,
            "recu": receipt,
            "montant": str(payment.amount),
            "mode": payment.method,
            "reste_du": str(invoice.amount_ttc - invoice.paid_amount),
        },
    )
    return PaymentResult(payment, replayed=False)


def cancel_invoice(
    session: Session,
    actor_id: uuid.UUID,
    invoice_id: uuid.UUID,
    reason: str,
    *,
    ip_address: str | None = None,
) -> SubscriptionInvoice:
    """Annule une facture sans paiement ; son numéro reste consommé. L'appelant commit."""
    require_platform(session, actor_id)
    cleaned = _clean(reason) or ""
    if not REASON_MIN_LENGTH <= len(cleaned) <= REASON_MAX_LENGTH:
        raise BusinessRuleError(
            f"Motif d'annulation de {REASON_MIN_LENGTH} à {REASON_MAX_LENGTH} caractères."
        )
    invoice = _locked_invoice(session, invoice_id)
    if invoice.cancelled_at is not None:
        raise ConflictError("Facture déjà annulée.")
    if invoice.paid_amount > 0:
        raise BusinessRuleError(
            "Facture partiellement ou totalement payée : annulation impossible."
        )
    invoice.cancelled_at = utcnow()
    invoice.cancel_reason = cleaned
    invoice.cancelled_by_user_id = actor_id
    session.flush()
    record_event(
        session,
        action="subscription_invoice.cancelled",
        entity_type="subscription_invoice",
        entity_id=invoice.id,
        actor_user_id=actor_id,
        ip_address=ip_address,
        payload={"numero": invoice.number, "motif": cleaned},
    )
    return invoice


def get_invoice(
    session: Session, actor_id: uuid.UUID, invoice_id: uuid.UUID
) -> tuple[SubscriptionInvoice, str, list[SubscriptionPayment]]:
    require_platform(session, actor_id)
    row = session.execute(
        select(SubscriptionInvoice, Company.legal_name)
        .join(Company, Company.id == SubscriptionInvoice.company_id)
        .where(SubscriptionInvoice.id == invoice_id)
    ).one_or_none()
    if row is None:
        raise NotFoundError("Facture introuvable.")
    payments = list(
        session.scalars(
            select(SubscriptionPayment)
            .where(SubscriptionPayment.invoice_id == invoice_id)
            .order_by(SubscriptionPayment.received_on, SubscriptionPayment.receipt_number)
        )
    )
    return row[0], row[1], payments


def get_payment(
    session: Session, actor_id: uuid.UUID, payment_id: uuid.UUID
) -> tuple[SubscriptionPayment, SubscriptionInvoice, str]:
    require_platform(session, actor_id)
    row = session.execute(
        select(SubscriptionPayment, SubscriptionInvoice, Company.legal_name)
        .join(SubscriptionInvoice, SubscriptionInvoice.id == SubscriptionPayment.invoice_id)
        .join(Company, Company.id == SubscriptionInvoice.company_id)
        .where(SubscriptionPayment.id == payment_id)
    ).one_or_none()
    if row is None:
        raise NotFoundError("Paiement introuvable.")
    return row[0], row[1], row[2]


def list_invoices(
    session: Session,
    actor_id: uuid.UUID,
    *,
    as_of: date,
    status: InvoiceStatus | None = None,
    company_id: uuid.UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> InvoicePage:
    require_platform(session, actor_id)
    if not 1 <= limit <= 200 or offset < 0:
        raise BusinessRuleError("Pagination invalide.")
    filters: list[ColumnElement[bool]] = []
    if status is not None:
        filters.append(_status_clause(status, as_of))
    if company_id is not None:
        filters.append(SubscriptionInvoice.company_id == company_id)
    total = (
        session.scalar(select(func.count()).select_from(SubscriptionInvoice).where(*filters)) or 0
    )
    rows = session.execute(
        select(SubscriptionInvoice, Company.legal_name)
        .join(Company, Company.id == SubscriptionInvoice.company_id)
        .where(*filters)
        .order_by(SubscriptionInvoice.issue_date.desc(), SubscriptionInvoice.number.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    items = [InvoiceRow(invoice, name, status_of(invoice, as_of)) for invoice, name in rows]
    return InvoicePage(items, total, limit, offset)


def metrics(session: Session, actor_id: uuid.UUID, *, as_of: date) -> BillingMetrics:
    """Indicateurs exacts à une date : aucune estimation, aucun flottant.

    MRR « facturé » = somme, sur les factures non annulées dont la période couvre
    `as_of`, du montant HT divisé par la durée en mois (fraction exacte, arrondie
    à l'unité inférieure à la fin). ARR = 12 × MRR exact, arrondi de même.
    """
    require_platform(session, actor_id)
    inv = SubscriptionInvoice
    live = inv.cancelled_at.is_(None)
    covering = and_(live, inv.period_start <= as_of, inv.period_end > as_of)
    exact = Fraction(0)
    for months, amount in session.execute(
        select(inv.period_months, func.sum(inv.amount_ht))
        .where(covering)
        .group_by(inv.period_months)
    ):
        exact += Fraction(int(amount), int(months))
    active_clients = session.scalar(
        select(func.count(func.distinct(inv.company_id))).where(covering)
    )
    remaining = inv.amount_ttc - inv.paid_amount
    outstanding = session.scalar(select(func.coalesce(func.sum(remaining), 0)).where(live))
    overdue_amount, overdue_count = session.execute(
        select(func.coalesce(func.sum(remaining), 0), func.count()).where(
            _status_clause(InvoiceStatus.OVERDUE, as_of)
        )
    ).one()
    month_start = as_of.replace(day=1)
    collected = session.scalar(
        select(func.coalesce(func.sum(SubscriptionPayment.amount), 0)).where(
            SubscriptionPayment.received_on >= month_start,
            SubscriptionPayment.received_on <= as_of,
        )
    )
    counts = {
        status: int(
            session.scalar(
                select(func.count()).select_from(inv).where(_status_clause(status, as_of))
            )
            or 0
        )
        for status in InvoiceStatus
    }
    return BillingMetrics(
        as_of=as_of,
        mrr=exact.numerator // exact.denominator,
        arr=(exact * 12).numerator // (exact * 12).denominator,
        active_clients=int(active_clients or 0),
        outstanding=int(outstanding or 0),
        overdue_amount=int(overdue_amount),
        overdue_count=int(overdue_count),
        collected_month=int(collected or 0),
        counts=counts,
    )


def record_export(
    session: Session,
    actor_id: uuid.UUID,
    entity_type: str,
    entity_id: uuid.UUID,
    *,
    number: str,
    ip_address: str | None,
) -> None:
    """Trace la sortie d'un PDF de facture ou de reçu ; l'appelant commit."""
    record_event(
        session,
        action=f"{entity_type}.exported",
        entity_type=entity_type,
        entity_id=entity_id,
        actor_user_id=actor_id,
        ip_address=ip_address,
        payload={"numero": number},
    )
