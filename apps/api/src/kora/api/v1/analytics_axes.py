"""Comptabilité analytique multi-axes (P07-C) : valeurs, modèles, ventilation, marge.

Chaque axe répartit la totalité du montant d'une ligne validée (classes 6 et 7),
indépendamment des autres axes et de la ventilation par centre. Un rapport porte sur
un seul axe : deux axes ne s'additionnent jamais. Module « analytics » requis.
"""

import uuid
from datetime import date, datetime
from typing import Annotated, Self

from fastapi import APIRouter, Query, status
from pydantic import BaseModel, Field, model_validator

from kora.accounting.analytic_axis_allocation import (
    AxisVersion,
    allocate_line,
    correct_line,
    read_versions,
)
from kora.accounting.analytic_axis_report import Margin, read_axis_report
from kora.accounting.analytic_axis_templates import create_template, list_templates
from kora.accounting.analytic_axis_values import create_value, list_values
from kora.api.v1.common import (
    TENANT_ERRORS,
    WRITE_ERRORS,
    Limit,
    Offset,
    Page,
    RequestBody,
    SignedMoney,
)
from kora.auth.deps import DbSession
from kora.core.errors import BusinessRuleError, ErrorResponse
from kora.tenancy.deps import EntriesRead, EntriesWrite
from kora.tenancy.module_config import require_enabled_module
from kora.tenancy.modules import Module

router = APIRouter(
    prefix="/companies/{company_id}/analytics/axes/{axis_id}", tags=["analytique multi-axes"]
)


class AxisValueOut(BaseModel):
    id: uuid.UUID
    code: str
    label: str


class AxisValueCreate(RequestBody):
    code: str = Field(min_length=1, max_length=64)
    label: str = Field(min_length=1, max_length=200)


class AxisResourceCreated(BaseModel):
    id: uuid.UUID


class AxisWeight(RequestBody):
    value_id: uuid.UUID
    weight: int = Field(ge=1, le=1_000_000)


class AxisWeightOut(BaseModel):
    value_id: uuid.UUID
    weight: int


class AxisTemplateCreate(RequestBody):
    name: str = Field(min_length=1, max_length=120)
    weights: list[AxisWeight] = Field(min_length=1, max_length=200)


class AxisTemplateOut(BaseModel):
    id: uuid.UUID
    name: str
    weights: list[AxisWeightOut]


class AxisTemplatePage(BaseModel):
    items: list[AxisTemplateOut]
    limit: int
    offset: int


class AxisAllocationRequest(RequestBody):
    """Poids saisis OU modèle de l'axe, jamais les deux."""

    weights: list[AxisWeight] | None = Field(default=None, min_length=1, max_length=200)
    template_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _one_source(self) -> Self:
        if (self.weights is None) == (self.template_id is None):
            raise ValueError("Indiquez soit des poids, soit un modèle.")
        return self


class AxisCorrectionRequest(AxisAllocationRequest):
    reason: str = Field(min_length=3, max_length=500)
    expected_version: int = Field(ge=1)


class AxisShareOut(BaseModel):
    value_id: uuid.UUID
    weight: int
    amount: SignedMoney


class AxisVersionOut(BaseModel):
    version: int  # 1 = ventilation initiale
    reason: str | None
    template_id: uuid.UUID | None
    created_at: datetime
    shares: list[AxisShareOut]


class AxisAllocationHistory(BaseModel):
    line_id: uuid.UUID
    axis_id: uuid.UUID
    current_version: int  # 0 = ligne non ventilée sur cet axe
    versions: list[AxisVersionOut]  # de la plus récente à l'initiale


class MarginOut(BaseModel):
    income: SignedMoney
    expenses: SignedMoney
    margin: SignedMoney


class ValueMarginOut(MarginOut):
    value_id: uuid.UUID
    code: str
    label: str


class AxisReportOut(BaseModel):
    axis_id: uuid.UUID
    axis_code: str
    axis_label: str
    date_from: date
    date_to: date
    rows: list[ValueMarginOut]
    other_values: MarginOut | None  # valeurs hors filtre ; null sans filtre
    unallocated: MarginOut
    total: MarginOut  # tout l'axe, quel que soit le filtre
    ledger: MarginOut  # grand livre seul, sur la même période
    reconciled: bool  # total == ledger


def _weights(items: list[AxisWeight]) -> dict[uuid.UUID, int]:
    weights = {item.value_id: item.weight for item in items}
    if len(weights) != len(items):
        raise BusinessRuleError("Une valeur ne peut figurer qu'une fois.")
    return weights


def _version(item: AxisVersion) -> AxisVersionOut:
    return AxisVersionOut.model_validate(item, from_attributes=True)


def _margin(amounts: Margin) -> MarginOut:
    return MarginOut(income=amounts.income, expenses=amounts.expenses, margin=amounts.margin)


@router.get("/values", responses=TENANT_ERRORS)
def list_axis_values(
    tenant: EntriesRead, db: DbSession, axis_id: uuid.UUID, limit: Limit = 200, offset: Offset = 0
) -> Page[AxisValueOut]:
    require_enabled_module(db, tenant.company_id, Module.ANALYTICS)
    values, total = list_values(
        db, tenant.user, tenant.company_id, axis_id, limit=limit, offset=offset
    )
    return Page(
        items=[AxisValueOut(id=v.id, code=v.code, label=v.label) for v in values],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/values", status_code=status.HTTP_201_CREATED, responses=WRITE_ERRORS)
def create_axis_value(
    tenant: EntriesWrite, db: DbSession, axis_id: uuid.UUID, body: AxisValueCreate
) -> AxisResourceCreated:
    """Ajoute une valeur (code normalisé, unique dans l'axe) ; audité."""
    require_enabled_module(db, tenant.company_id, Module.ANALYTICS)
    value_id = create_value(
        db, tenant.user, tenant.company_id, axis_id, code=body.code, label=body.label
    )
    db.commit()
    return AxisResourceCreated(id=value_id)


@router.get("/templates", responses=TENANT_ERRORS)
def list_axis_templates(
    tenant: EntriesRead, db: DbSession, axis_id: uuid.UUID, limit: Limit = 200, offset: Offset = 0
) -> AxisTemplatePage:
    require_enabled_module(db, tenant.company_id, Module.ANALYTICS)
    templates = list_templates(
        db, tenant.user, tenant.company_id, axis_id, limit=limit, offset=offset
    )
    return AxisTemplatePage(
        items=[
            AxisTemplateOut(
                id=t.id,
                name=t.name,
                weights=[AxisWeightOut(value_id=k, weight=w) for k, w in t.weights.items()],
            )
            for t in templates
        ],
        limit=limit,
        offset=offset,
    )


@router.post("/templates", status_code=status.HTTP_201_CREATED, responses=WRITE_ERRORS)
def create_axis_template(
    tenant: EntriesWrite, db: DbSession, axis_id: uuid.UUID, body: AxisTemplateCreate
) -> AxisResourceCreated:
    """Ajoute un modèle de ventilation (nom unique dans l'axe) ; audité."""
    require_enabled_module(db, tenant.company_id, Module.ANALYTICS)
    template_id = create_template(
        db,
        tenant.user,
        tenant.company_id,
        axis_id,
        name=body.name,
        weights=_weights(body.weights),
    )
    db.commit()
    return AxisResourceCreated(id=template_id)


@router.get("/lines/{line_id}/allocation", responses=TENANT_ERRORS)
def get_axis_allocation(
    tenant: EntriesRead, db: DbSession, axis_id: uuid.UUID, line_id: uuid.UUID
) -> AxisAllocationHistory:
    """Ventilation courante et historique des versions d'une ligne sur l'axe."""
    require_enabled_module(db, tenant.company_id, Module.ANALYTICS)
    versions = read_versions(db, tenant.user, tenant.company_id, axis_id, line_id)
    return AxisAllocationHistory(
        line_id=line_id,
        axis_id=axis_id,
        current_version=versions[0].version if versions else 0,
        versions=[_version(v) for v in versions],
    )


@router.post(
    "/lines/{line_id}/allocation", status_code=status.HTTP_201_CREATED, responses=WRITE_ERRORS
)
def allocate_line_on_axis(
    tenant: EntriesWrite,
    db: DbSession,
    axis_id: uuid.UUID,
    line_id: uuid.UUID,
    body: AxisAllocationRequest,
) -> AxisVersionOut:
    """Ventilation initiale d'une ligne validée (montant conservé exactement) ; auditée."""
    require_enabled_module(db, tenant.company_id, Module.ANALYTICS)
    version = allocate_line(
        db,
        tenant.user,
        tenant.company_id,
        axis_id,
        line_id,
        weights=None if body.weights is None else _weights(body.weights),
        template_id=body.template_id,
    )
    result = _version(version)
    db.commit()
    return result


@router.post(
    "/lines/{line_id}/allocation/corrections",
    status_code=status.HTTP_201_CREATED,
    responses=WRITE_ERRORS,
)
def correct_line_on_axis(
    tenant: EntriesWrite,
    db: DbSession,
    axis_id: uuid.UUID,
    line_id: uuid.UUID,
    body: AxisCorrectionRequest,
) -> AxisVersionOut:
    """Nouvelle version motivée ; 409 si une autre correction est intervenue."""
    require_enabled_module(db, tenant.company_id, Module.ANALYTICS)
    version = correct_line(
        db,
        tenant.user,
        tenant.company_id,
        axis_id,
        line_id,
        weights=None if body.weights is None else _weights(body.weights),
        template_id=body.template_id,
        reason=body.reason,
        expected_version=body.expected_version,
    )
    result = _version(version)
    db.commit()
    return result


@router.get("/report", responses={**TENANT_ERRORS, 422: {"model": ErrorResponse}})
def get_axis_report(
    tenant: EntriesRead,
    db: DbSession,
    axis_id: uuid.UUID,
    fiscal_year_id: uuid.UUID,
    date_from: date | None = None,
    date_to: date | None = None,
    value_id: Annotated[
        list[uuid.UUID] | None, Query(max_length=200, description="Valeurs de l'axe ; toutes sinon")
    ] = None,
) -> AxisReportOut:
    """Produits, charges et marge par valeur de l'axe, rapprochés du grand livre."""
    require_enabled_module(db, tenant.company_id, Module.ANALYTICS)
    report = read_axis_report(
        tenant.user,
        tenant.company_id,
        axis_id,
        fiscal_year_id=fiscal_year_id,
        date_from=date_from,
        date_to=date_to,
        value_ids=value_id or [],
    )
    return AxisReportOut(
        axis_id=report.axis.id,
        axis_code=report.axis.code,
        axis_label=report.axis.label,
        date_from=report.date_from,
        date_to=report.date_to,
        rows=[
            ValueMarginOut(
                value_id=row.value_id,
                code=row.code,
                label=row.label,
                income=row.amounts.income,
                expenses=row.amounts.expenses,
                margin=row.amounts.margin,
            )
            for row in report.rows
        ],
        other_values=None if report.other_values is None else _margin(report.other_values),
        unallocated=_margin(report.unallocated),
        total=_margin(report.total),
        ledger=_margin(report.ledger),
        reconciled=report.reconciled,
    )
