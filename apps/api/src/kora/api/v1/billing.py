"""Facturation des abonnements Kora (C02-A) : administration plateforme uniquement.

Aucun paiement en ligne : les règlements sont saisis après réception (D5).
"""

import uuid
from datetime import date, datetime
from typing import Annotated, Any
from urllib.parse import quote

from fastapi import APIRouter, Query, Response, status
from pydantic import BaseModel, BeforeValidator, Field, StrictInt, StringConstraints

from kora.api.v1.common import TENANT_ERRORS, WRITE_ERRORS, Limit, Money, Offset, RequestBody
from kora.auth.deps import Ctx, CurrentUser, DbSession
from kora.billing import documents, service
from kora.billing.service import InvoiceStatus
from kora.core import quota
from kora.core.config import get_settings
from kora.core.errors import ErrorResponse, TooManyRequestsError
from kora.exports.pdf import render as render_pdf
from kora.models.billing import PaymentMethod, SubscriptionInvoice, SubscriptionPayment
from kora.models.common import utcnow

router = APIRouter(tags=["billing"])


def _iso_date_only(value: object) -> object:
    """Refuse les horodatages numériques que le mode souple convertirait en date."""
    if not isinstance(value, str | date):
        raise ValueError("Date civile AAAA-MM-JJ attendue.")
    return value


CivilDate = Annotated[date, BeforeValidator(_iso_date_only)]
AsOf = Annotated[date | None, Query(description="Date d'observation (défaut : aujourd'hui UTC)")]


class InvoiceIn(RequestBody):
    company_id: uuid.UUID
    label: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    period_start: CivilDate
    period_months: Annotated[StrictInt, Field(ge=1, le=36)]
    issue_date: CivilDate
    due_date: CivilDate
    amount_ht: Money
    vat_rate_bp: Annotated[
        StrictInt,
        Field(ge=0, le=10_000, description="Taux de TVA explicite en points de base (1800 = 18 %)"),
    ]
    offer_code: Annotated[str | None, Field(max_length=64)] = None
    offer_version: Annotated[StrictInt | None, Field(ge=1)] = None


class PaymentIn(RequestBody):
    amount: Money
    method: PaymentMethod
    reference: Annotated[str | None, Field(max_length=80)] = None
    received_on: CivilDate
    idempotency_key: Annotated[str, Field(min_length=8, max_length=64)]
    note: Annotated[str | None, Field(max_length=500)] = None


class CancellationIn(RequestBody):
    reason: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=service.REASON_MIN_LENGTH,
            max_length=service.REASON_MAX_LENGTH,
        ),
    ]


class InvoiceOut(BaseModel):
    id: uuid.UUID
    number: str
    company_id: uuid.UUID
    company_name: str
    offer_code: str | None
    offer_version: int | None
    label: str
    period_start: date
    period_months: int
    period_end: date
    issue_date: date
    due_date: date
    currency: str
    amount_ht: Money
    vat_rate_bp: int
    vat_amount: Money
    amount_ttc: Money
    paid_amount: Money
    remaining: Money
    status: InvoiceStatus
    cancelled_at: datetime | None
    cancel_reason: str | None


class PaymentOut(BaseModel):
    id: uuid.UUID
    invoice_id: uuid.UUID
    receipt_number: str
    amount: Money
    method: PaymentMethod
    reference: str | None
    received_on: date
    note: str | None
    created_at: datetime


class InvoiceDetailOut(InvoiceOut):
    payments: list[PaymentOut]


class PaymentRecordedOut(BaseModel):
    payment: PaymentOut
    replayed: bool
    invoice: InvoiceOut


class InvoicePageOut(BaseModel):
    items: list[InvoiceOut]
    total: int
    limit: int
    offset: int


class StatusCount(BaseModel):
    status: InvoiceStatus
    count: int


class BillingMetricsOut(BaseModel):
    as_of: date
    currency: str
    mrr: Money
    arr: Money
    active_clients: int
    outstanding: Money
    overdue_amount: Money
    overdue_count: int
    collected_month: Money
    counts: list[StatusCount]


def _today(as_of: date | None) -> date:
    return as_of if as_of is not None else utcnow().date()


def _invoice_out(invoice: SubscriptionInvoice, company_name: str, as_of: date) -> InvoiceOut:
    return InvoiceOut(
        id=invoice.id,
        number=invoice.number,
        company_id=invoice.company_id,
        company_name=company_name,
        offer_code=invoice.offer_code,
        offer_version=invoice.offer_version,
        label=invoice.label,
        period_start=invoice.period_start,
        period_months=invoice.period_months,
        period_end=invoice.period_end,
        issue_date=invoice.issue_date,
        due_date=invoice.due_date,
        currency=invoice.currency,
        amount_ht=invoice.amount_ht,
        vat_rate_bp=invoice.vat_rate_bp,
        vat_amount=invoice.vat_amount,
        amount_ttc=invoice.amount_ttc,
        paid_amount=invoice.paid_amount,
        remaining=invoice.amount_ttc - invoice.paid_amount,
        status=service.status_of(invoice, as_of),
        cancelled_at=invoice.cancelled_at,
        cancel_reason=invoice.cancel_reason,
    )


def _payment_out(payment: SubscriptionPayment) -> PaymentOut:
    return PaymentOut(
        id=payment.id,
        invoice_id=payment.invoice_id,
        receipt_number=payment.receipt_number,
        amount=payment.amount,
        method=PaymentMethod(payment.method),
        reference=payment.reference,
        received_on=payment.received_on,
        note=payment.note,
        created_at=payment.created_at,
    )


@router.get("/platform/billing/metrics", responses=TENANT_ERRORS)
def billing_metrics(user: CurrentUser, db: DbSession, as_of: AsOf = None) -> BillingMetricsOut:
    """MRR facturé, encours, impayés échus et encaissements du mois, à une date."""
    result = service.metrics(db, user.id, as_of=_today(as_of))
    return BillingMetricsOut(
        as_of=result.as_of,
        currency="GNF",
        mrr=result.mrr,
        arr=result.arr,
        active_clients=result.active_clients,
        outstanding=result.outstanding,
        overdue_amount=result.overdue_amount,
        overdue_count=result.overdue_count,
        collected_month=result.collected_month,
        counts=[StatusCount(status=key, count=value) for key, value in result.counts.items()],
    )


@router.get("/platform/billing/invoices", responses=TENANT_ERRORS)
def list_billing_invoices(
    user: CurrentUser,
    db: DbSession,
    limit: Limit = 50,
    offset: Offset = 0,
    status_filter: Annotated[InvoiceStatus | None, Query(alias="status")] = None,
    company_id: uuid.UUID | None = None,
    as_of: AsOf = None,
) -> InvoicePageOut:
    day = _today(as_of)
    page = service.list_invoices(
        db, user.id, as_of=day, status=status_filter, company_id=company_id,
        limit=limit, offset=offset,
    )  # fmt: skip
    return InvoicePageOut(
        items=[_invoice_out(row.invoice, row.company_name, day) for row in page.items],
        total=page.total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/platform/billing/invoices", responses=WRITE_ERRORS, status_code=status.HTTP_201_CREATED
)
def create_billing_invoice(
    body: InvoiceIn, user: CurrentUser, db: DbSession, ctx: Ctx
) -> InvoiceDetailOut:
    """Émet une facture numérotée sans trou ; taux de TVA toujours explicite."""
    invoice = service.create_invoice(
        db,
        user.id,
        service.InvoiceInput(
            company_id=body.company_id,
            label=body.label,
            period_start=body.period_start,
            period_months=body.period_months,
            issue_date=body.issue_date,
            due_date=body.due_date,
            amount_ht=body.amount_ht,
            vat_rate_bp=body.vat_rate_bp,
            offer_code=body.offer_code,
            offer_version=body.offer_version,
        ),
        ip_address=ctx.ip_address,
    )
    db.commit()
    invoice, name, _ = service.get_invoice(db, user.id, invoice.id)
    out = _invoice_out(invoice, name, utcnow().date())
    return InvoiceDetailOut(**out.model_dump(), payments=[])


@router.get("/platform/billing/invoices/{invoice_id}", responses=TENANT_ERRORS)
def get_billing_invoice(
    invoice_id: uuid.UUID, user: CurrentUser, db: DbSession, as_of: AsOf = None
) -> InvoiceDetailOut:
    invoice, name, payments = service.get_invoice(db, user.id, invoice_id)
    out = _invoice_out(invoice, name, _today(as_of))
    return InvoiceDetailOut(**out.model_dump(), payments=[_payment_out(p) for p in payments])


@router.post(
    "/platform/billing/invoices/{invoice_id}/payments",
    responses=WRITE_ERRORS,
    status_code=status.HTTP_201_CREATED,
)
def record_billing_payment(
    invoice_id: uuid.UUID, body: PaymentIn, user: CurrentUser, db: DbSession, ctx: Ctx
) -> PaymentRecordedOut:
    """Saisit un règlement déjà reçu et numérote son reçu.

    Rejeu de la même clé d'idempotence avec les mêmes données : même paiement,
    `replayed` vrai. Même clé, autres données : 409. Trop-perçu : 422.
    """
    today = utcnow().date()
    result = service.record_payment(
        db,
        user.id,
        invoice_id,
        service.PaymentInput(
            amount=body.amount,
            method=body.method,
            reference=body.reference,
            received_on=body.received_on,
            idempotency_key=body.idempotency_key,
            note=body.note,
        ),
        today=today,
        ip_address=ctx.ip_address,
    )
    db.commit()
    invoice, name, _ = service.get_invoice(db, user.id, invoice_id)
    return PaymentRecordedOut(
        payment=_payment_out(result.payment),
        replayed=result.replayed,
        invoice=_invoice_out(invoice, name, today),
    )


@router.post("/platform/billing/invoices/{invoice_id}/cancellation", responses=WRITE_ERRORS)
def cancel_billing_invoice(
    invoice_id: uuid.UUID, body: CancellationIn, user: CurrentUser, db: DbSession, ctx: Ctx
) -> InvoiceOut:
    """Annule une facture sans paiement ; le numéro reste consommé (409 si déjà annulée)."""
    service.cancel_invoice(db, user.id, invoice_id, body.reason, ip_address=ctx.ip_address)
    db.commit()
    invoice, name, _ = service.get_invoice(db, user.id, invoice_id)
    return _invoice_out(invoice, name, utcnow().date())


_PDF_FILE: dict[int | str, dict[str, Any]] = {
    200: {
        "content": {"application/pdf": {"schema": {"type": "string", "format": "binary"}}},
        "description": "PDF",
    },
    **TENANT_ERRORS,
    429: {"model": ErrorResponse},
}


def _pdf_response(content: bytes, filename: str) -> Response:
    return Response(
        content=content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f"attachment; filename=\"{filename}\"; filename*=UTF-8''{quote(filename)}"
            ),
            "Cache-Control": "no-store",
        },
    )


def _check_export_quota(user_id: uuid.UUID) -> None:
    limit = get_settings().exports_per_user_per_hour
    if not quota.allowed("export-user", str(user_id), limit=limit, window_seconds=quota.HOUR):
        raise TooManyRequestsError(
            f"Limite de {limit} exports par heure atteinte pour votre compte.",
            headers={"Retry-After": quota.retry_after(quota.HOUR)},
        )


@router.get(
    "/platform/billing/invoices/{invoice_id}/pdf", response_class=Response, responses=_PDF_FILE
)
def billing_invoice_pdf(
    invoice_id: uuid.UUID, user: CurrentUser, db: DbSession, ctx: Ctx
) -> Response:
    invoice, name, payments = service.get_invoice(db, user.id, invoice_id)
    _check_export_quota(user.id)
    settings = get_settings()
    now = utcnow()
    content = render_pdf(
        documents.invoice_document(
            invoice,
            name,
            payments,
            service.status_of(invoice, now.date()),
            issuer_name=settings.billing_issuer_name,
            issuer_identifiers=settings.billing_issuer_identifiers,
            generated_at=now,
        )
    )
    service.record_export(
        db,
        user.id,
        "subscription_invoice",
        invoice.id,
        number=invoice.number,
        ip_address=ctx.ip_address,
    )
    db.commit()
    return _pdf_response(content, f"facture-{invoice.number}.pdf")


@router.get(
    "/platform/billing/payments/{payment_id}/pdf", response_class=Response, responses=_PDF_FILE
)
def billing_receipt_pdf(
    payment_id: uuid.UUID, user: CurrentUser, db: DbSession, ctx: Ctx
) -> Response:
    payment, invoice, name = service.get_payment(db, user.id, payment_id)
    _check_export_quota(user.id)
    settings = get_settings()
    content = render_pdf(
        documents.receipt_document(
            payment,
            invoice,
            name,
            issuer_name=settings.billing_issuer_name,
            issuer_identifiers=settings.billing_issuer_identifiers,
            generated_at=utcnow(),
        )
    )
    service.record_export(
        db,
        user.id,
        "subscription_payment",
        payment.id,
        number=payment.receipt_number,
        ip_address=ctx.ip_address,
    )
    db.commit()
    return _pdf_response(content, f"recu-{payment.receipt_number}.pdf")
