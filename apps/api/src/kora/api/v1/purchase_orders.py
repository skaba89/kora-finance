"""Routes des bons de commande fournisseurs et de leur approbation (L03).

Lecture et préparation : permissions des achats (`purchases:read`,
`purchases:manage`). Approbation et refus : `purchases:approve` (dirigeant,
administrateur de cabinet). Un bon de commande n'écrit jamais en comptabilité ;
un bon approuvé devient une facture fournisseur en brouillon.
"""

import uuid
from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select

from kora.accounting.entries import Actor
from kora.api.v1.common import WRITE_ERRORS, Limit, Money, Offset, RequestBody
from kora.auth.deps import Ctx, DbSession
from kora.core.errors import ErrorResponse
from kora.models.organization import FiscalYear
from kora.models.purchases import PurchaseDocument, PurchaseOrder, PurchaseOrderLine
from kora.purchases import orders
from kora.purchases import service as purchases_service
from kora.purchases.orders import Invoicing, OrderData
from kora.purchases.service import LineData
from kora.tenancy.deps import PurchasesApprove, PurchasesManage, PurchasesRead, TenantContext

router = APIRouter(prefix="/companies/{company_id}", tags=["achats"])

OrderStatusParam = Literal["DRAFT", "SUBMITTED", "APPROVED", "REJECTED", "CANCELLED"]


def _actor(tenant: TenantContext, ctx: Ctx) -> Actor:
    return Actor(tenant.company_id, tenant.user.id, ctx)


class PurchaseOrderLineIn(BaseModel):
    label: Annotated[str, Field(min_length=1, max_length=200)]
    # Quantité en millièmes : 2,5 kg = 2500 (jamais de flottant).
    quantity: Annotated[int, Field(gt=0)]
    unit_price_ht: Money
    discount_bp: Annotated[int, Field(default=0, ge=0, le=10_000)]
    tax_rate_id: uuid.UUID | None = None
    tax_exempt_reason: Annotated[str | None, Field(max_length=200)] = None


class PurchaseOrderLineOut(BaseModel):
    line_no: int
    label: str
    quantity: int
    unit_price_ht: Money
    discount_bp: int
    tax_rate_id: uuid.UUID | None
    tax_bp_snapshot: int | None
    tax_exempt_reason: str | None
    line_ht: Money
    line_tax: Money
    line_ttc: Money


class PurchaseOrderOut(BaseModel):
    id: uuid.UUID
    status: OrderStatusParam
    number: int | None
    display_number: str | None
    partner_id: uuid.UUID
    order_date: date
    expected_on: date | None
    reference: str | None
    notes: str | None
    currency: str
    total_ht: Money
    total_tax: Money
    total_ttc: Money
    created_by_user_id: uuid.UUID
    submitted_by_user_id: uuid.UUID | None
    submitted_at: str | None
    decided_by_user_id: uuid.UUID | None
    decided_at: str | None
    decision_comment: str | None
    self_approved: bool
    cancelled_at: str | None
    cancel_reason: str | None
    created_at: str
    # Budget d'achat engagé (L04) et approbation au-delà du disponible.
    budget_id: uuid.UUID | None
    over_budget: bool
    # Factures vivantes (brouillon ou émise) issues du bon.
    invoiced_count: int
    invoiced_ttc: Money


class PurchaseOrderInvoiceOut(BaseModel):
    id: uuid.UUID
    status: Literal["DRAFT", "ISSUED", "CANCELLED"]
    number: int | None
    # Numéro complet « FACH-2027-00042 » ; None pour un brouillon.
    display_number: str | None = None
    total_ttc: Money
    created_at: str


class PurchaseOrderDetailOut(PurchaseOrderOut):
    lines: list[PurchaseOrderLineOut]
    invoices: list[PurchaseOrderInvoiceOut]


class PurchaseOrdersOut(BaseModel):
    items: list[PurchaseOrderOut]
    total: int


class PurchaseOrderCreate(RequestBody):
    partner_id: uuid.UUID
    lines: Annotated[list[PurchaseOrderLineIn], Field(min_length=1, max_length=50)]
    order_date: date | None = None
    expected_on: date | None = None
    notes: Annotated[str | None, Field(max_length=2000)] = None
    reference: Annotated[str | None, Field(max_length=100)] = None
    budget_id: uuid.UUID | None = None


class PurchaseOrderUpdate(RequestBody):
    """PATCH partiel d'un brouillon ; « lines » remplace toutes les lignes."""

    order_date: date | None = None
    expected_on: date | None = None
    notes: Annotated[str | None, Field(max_length=2000)] = None
    reference: Annotated[str | None, Field(max_length=100)] = None
    # null retire le rattachement au budget.
    budget_id: uuid.UUID | None = None
    lines: Annotated[list[PurchaseOrderLineIn] | None, Field(min_length=1, max_length=50)] = None

    @model_validator(mode="after")
    def _not_empty(self) -> "PurchaseOrderUpdate":
        if not self.model_fields_set:
            raise ValueError("Aucune modification fournie.")
        return self


class PurchaseOrderApproveIn(RequestBody):
    comment: Annotated[str | None, Field(max_length=1000)] = None


class PurchaseOrderReasonIn(RequestBody):
    reason: Annotated[str, Field(min_length=1, max_length=1000)]


class PurchaseOrderInvoicedOut(BaseModel):
    order_id: uuid.UUID
    invoice_id: uuid.UUID


def _lines(body_lines: list[PurchaseOrderLineIn]) -> tuple[LineData, ...]:
    return tuple(
        LineData(
            label=line.label,
            quantity=line.quantity,
            unit_price_ht=line.unit_price_ht,
            discount_bp=line.discount_bp,
            tax_rate_id=line.tax_rate_id,
            tax_exempt_reason=line.tax_exempt_reason,
        )
        for line in body_lines
    )


def _iso(value: object) -> str | None:
    return value.isoformat() if value is not None else None  # type: ignore[attr-defined]


def _out(
    order: PurchaseOrder, year_start: date | None, invoicing: Invoicing | None
) -> dict[str, Any]:
    return {
        "id": order.id,
        "status": order.status,
        "number": order.number,
        "display_number": (
            orders.format_order_number(year_start, order.number)
            if order.number is not None and year_start is not None
            else None
        ),
        "partner_id": order.partner_id,
        "order_date": order.order_date,
        "expected_on": order.expected_on,
        "reference": order.reference,
        "notes": order.notes,
        "currency": order.currency,
        "total_ht": order.total_ht,
        "total_tax": order.total_tax,
        "total_ttc": order.total_ttc,
        "created_by_user_id": order.created_by_user_id,
        "submitted_by_user_id": order.submitted_by_user_id,
        "submitted_at": _iso(order.submitted_at),
        "decided_by_user_id": order.decided_by_user_id,
        "decided_at": _iso(order.decided_at),
        "decision_comment": order.decision_comment,
        "self_approved": order.self_approved,
        "cancelled_at": _iso(order.cancelled_at),
        "cancel_reason": order.cancel_reason,
        "created_at": order.created_at.isoformat(),
        "budget_id": order.budget_id,
        "over_budget": order.over_budget,
        "invoiced_count": invoicing.count if invoicing else 0,
        "invoiced_ttc": invoicing.total_ttc if invoicing else 0,
    }


def _year_starts(
    db: DbSession, company_id: uuid.UUID, ids: set[uuid.UUID]
) -> dict[uuid.UUID, date]:
    if not ids:
        return {}
    rows = db.execute(
        select(FiscalYear.id, FiscalYear.start_date).where(
            FiscalYear.tenant_id == company_id, FiscalYear.id.in_(ids)
        )
    ).all()
    return {row[0]: row[1] for row in rows}


def _line_out(line: PurchaseOrderLine) -> PurchaseOrderLineOut:
    return PurchaseOrderLineOut(
        line_no=line.line_no,
        label=line.label,
        quantity=line.quantity,
        unit_price_ht=line.unit_price_ht,
        discount_bp=line.discount_bp,
        tax_rate_id=line.tax_rate_id,
        tax_bp_snapshot=line.tax_bp_snapshot,
        tax_exempt_reason=line.tax_exempt_reason,
        line_ht=line.line_ht,
        line_tax=line.line_tax,
        line_ttc=line.line_ttc,
    )


def _invoice_out(
    document: PurchaseDocument, numeros: dict[uuid.UUID, str]
) -> PurchaseOrderInvoiceOut:
    return PurchaseOrderInvoiceOut(
        id=document.id,
        status=document.status,
        number=document.number,
        display_number=numeros.get(document.id),
        total_ttc=document.total_ttc,
        created_at=document.created_at.isoformat(),
    )


def _detail(db: DbSession, company_id: uuid.UUID, order_id: uuid.UUID) -> PurchaseOrderDetailOut:
    order, lines = orders.get_order(db, company_id, order_id)
    starts = _year_starts(db, company_id, {order.fiscal_year_id})
    invoicing = orders.invoicing_for(db, company_id, [order.id]).get(order.id)
    factures = orders.order_invoices(db, company_id, order.id)
    numeros = purchases_service.display_numbers(db, company_id, factures)
    return PurchaseOrderDetailOut(
        **_out(order, starts.get(order.fiscal_year_id), invoicing),
        lines=[_line_out(line) for line in lines],
        invoices=[_invoice_out(d, numeros) for d in factures],
    )


@router.get("/purchase-orders", responses={404: {"model": ErrorResponse}})
def list_orders(
    tenant: PurchasesRead,
    db: DbSession,
    status_filter: Annotated[OrderStatusParam | None, Query(alias="status")] = None,
    partner_id: uuid.UUID | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> PurchaseOrdersOut:
    """Bons de commande du dossier, du plus récent au plus ancien."""
    items, total = orders.list_orders(
        db,
        tenant.company_id,
        status=status_filter,
        partner_id=partner_id,
        search=q,
        limit=limit,
        offset=offset,
    )
    starts = _year_starts(db, tenant.company_id, {o.fiscal_year_id for o in items})
    invoicing = orders.invoicing_for(db, tenant.company_id, [o.id for o in items])
    return PurchaseOrdersOut(
        items=[
            PurchaseOrderOut(**_out(o, starts.get(o.fiscal_year_id), invoicing.get(o.id)))
            for o in items
        ],
        total=total,
    )


@router.post("/purchase-orders", status_code=status.HTTP_201_CREATED, responses=WRITE_ERRORS)
def create_order(
    body: PurchaseOrderCreate, tenant: PurchasesManage, db: DbSession, ctx: Ctx
) -> PurchaseOrderDetailOut:
    order = orders.create_order(
        db,
        _actor(tenant, ctx),
        OrderData(
            partner_id=body.partner_id,
            lines=_lines(body.lines),
            order_date=body.order_date,
            expected_on=body.expected_on,
            notes=body.notes,
            reference=body.reference,
            budget_id=body.budget_id,
        ),
    )
    return _detail(db, tenant.company_id, order.id)


@router.get("/purchase-orders/{order_id}", responses={404: {"model": ErrorResponse}})
def get_order(order_id: uuid.UUID, tenant: PurchasesRead, db: DbSession) -> PurchaseOrderDetailOut:
    return _detail(db, tenant.company_id, order_id)


@router.patch("/purchase-orders/{order_id}", responses=WRITE_ERRORS)
def update_order(
    order_id: uuid.UUID,
    body: PurchaseOrderUpdate,
    tenant: PurchasesManage,
    db: DbSession,
    ctx: Ctx,
) -> PurchaseOrderDetailOut:
    changes: dict[str, object] = {
        name: getattr(body, name) for name in body.model_fields_set if name != "lines"
    }
    if "lines" in body.model_fields_set and body.lines is not None:
        changes["lines"] = _lines(body.lines)
    orders.update_draft(db, _actor(tenant, ctx), order_id, changes)
    return _detail(db, tenant.company_id, order_id)


@router.delete("/purchase-orders/{order_id}", status_code=204, responses=WRITE_ERRORS)
def delete_order(order_id: uuid.UUID, tenant: PurchasesManage, db: DbSession, ctx: Ctx) -> None:
    orders.delete_draft(db, _actor(tenant, ctx), order_id)


@router.post("/purchase-orders/{order_id}/submit", responses=WRITE_ERRORS)
def submit_order(
    order_id: uuid.UUID, tenant: PurchasesManage, db: DbSession, ctx: Ctx
) -> PurchaseOrderDetailOut:
    """Soumission à l'approbation : numéro BC définitif, contenu figé."""
    orders.submit_order(db, _actor(tenant, ctx), order_id)
    return _detail(db, tenant.company_id, order_id)


@router.post("/purchase-orders/{order_id}/approve", responses=WRITE_ERRORS)
def approve_order(
    order_id: uuid.UUID,
    body: PurchaseOrderApproveIn,
    tenant: PurchasesApprove,
    db: DbSession,
    ctx: Ctx,
) -> PurchaseOrderDetailOut:
    orders.approve_order(db, _actor(tenant, ctx), order_id, body.comment)
    return _detail(db, tenant.company_id, order_id)


@router.post("/purchase-orders/{order_id}/reject", responses=WRITE_ERRORS)
def reject_order(
    order_id: uuid.UUID,
    body: PurchaseOrderReasonIn,
    tenant: PurchasesApprove,
    db: DbSession,
    ctx: Ctx,
) -> PurchaseOrderDetailOut:
    orders.reject_order(db, _actor(tenant, ctx), order_id, body.reason)
    return _detail(db, tenant.company_id, order_id)


@router.post("/purchase-orders/{order_id}/cancel", responses=WRITE_ERRORS)
def cancel_order(
    order_id: uuid.UUID,
    body: PurchaseOrderReasonIn,
    tenant: PurchasesManage,
    db: DbSession,
    ctx: Ctx,
) -> PurchaseOrderDetailOut:
    orders.cancel_order(db, _actor(tenant, ctx), order_id, body.reason)
    return _detail(db, tenant.company_id, order_id)


@router.post(
    "/purchase-orders/{order_id}/invoice",
    status_code=status.HTTP_201_CREATED,
    responses=WRITE_ERRORS,
)
def invoice_order(
    order_id: uuid.UUID, tenant: PurchasesManage, db: DbSession, ctx: Ctx
) -> PurchaseOrderInvoicedOut:
    """Facture fournisseur en brouillon reprenant les lignes du bon approuvé."""
    invoice = orders.invoice_order(db, _actor(tenant, ctx), order_id)
    return PurchaseOrderInvoicedOut(order_id=order_id, invoice_id=invoice.id)
