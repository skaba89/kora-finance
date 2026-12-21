"""Comptabilité analytique (V08c) : centres, ventilation des lignes validées, totaux.

Le module « analytics » doit être actif pour le dossier (désactivé par défaut,
activé par l'administration plateforme). Le grand livre n'est jamais modifié :
les ventilations vivent dans une table séparée, additive et auditée. Une ligne
ventilée ne peut pas l'être une seconde fois (pas de modification silencieuse).
"""

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query, status
from pydantic import BaseModel, Field

from kora.accounting.analytic_axes import create_axis, list_axes
from kora.accounting.analytic_centers import create_center
from kora.accounting.analytic_correction import correct_allocation, current_version
from kora.accounting.analytic_lines import list_allocable_lines
from kora.accounting.analytic_query import list_centers
from kora.accounting.analytic_read import read_allocation
from kora.accounting.analytic_record import record_allocation
from kora.accounting.analytic_totals import read_center_totals
from kora.api.v1.common import TENANT_ERRORS, WRITE_ERRORS, RequestBody, SignedMoney
from kora.auth.deps import DbSession
from kora.core.errors import BusinessRuleError
from kora.tenancy.deps import EntriesRead, EntriesWrite
from kora.tenancy.module_config import require_enabled_module
from kora.tenancy.modules import Module

router = APIRouter(prefix="/companies/{company_id}/analytics", tags=["analytique"])


class AnalyticCenterOut(BaseModel):
    id: uuid.UUID
    code: str
    label: str


class AnalyticCenterPage(BaseModel):
    items: list[AnalyticCenterOut]
    limit: int
    offset: int


class AnalyticCenterCreate(RequestBody):
    code: str = Field(min_length=1, max_length=64)
    label: str = Field(min_length=1, max_length=200)


class AnalyticCenterCreated(BaseModel):
    id: uuid.UUID


class AnalyticAxisOut(BaseModel):
    id: uuid.UUID
    code: str
    label: str
    is_active: bool


class AnalyticAxisPage(BaseModel):
    items: list[AnalyticAxisOut]
    limit: int
    offset: int


class AnalyticAxisCreate(RequestBody):
    code: str = Field(min_length=1, max_length=64)
    label: str = Field(min_length=1, max_length=200)


class AnalyticAxisCreated(BaseModel):
    id: uuid.UUID


class CenterTotalOut(BaseModel):
    center_id: uuid.UUID
    code: str
    label: str
    amount: SignedMoney


class AllocableLineOut(BaseModel):
    line_id: uuid.UUID
    entry_date: date
    journal_code: str
    entry_number: int | None
    entry_label: str
    line_label: str | None
    account_number: str
    account_label: str
    amount: SignedMoney
    allocated: bool
    version: int = 0  # version courante (par centre : V08d ; sur un axe : P07-C)


class AllocableLinePage(BaseModel):
    items: list[AllocableLineOut]
    total: int
    limit: int
    offset: int


class AllocationWeight(RequestBody):
    center_id: uuid.UUID
    weight: int = Field(ge=1, le=1_000_000)


class AllocationRequest(RequestBody):
    weights: list[AllocationWeight] = Field(min_length=1, max_length=200)


class AllocationShare(BaseModel):
    center_id: uuid.UUID
    amount: SignedMoney


class AllocationOut(BaseModel):
    line_id: uuid.UUID
    shares: list[AllocationShare]
    # V08d : 0 = ventilation initiale ; n = n-ième correction.
    version: int = 0


class AllocationCorrectionRequest(AllocationRequest):
    reason: str = Field(min_length=3, max_length=500)
    expected_version: int = Field(ge=0)


def _weights(body: AllocationRequest | AllocationCorrectionRequest) -> dict[uuid.UUID, int]:
    weights: dict[uuid.UUID, int] = {}
    for item in body.weights:
        if item.center_id in weights:
            raise BusinessRuleError("Un centre ne peut figurer qu'une fois.")
        weights[item.center_id] = item.weight
    return weights


def _shares(line_id: uuid.UUID, amounts: dict[uuid.UUID, int], version: int = 0) -> AllocationOut:
    return AllocationOut(
        line_id=line_id,
        shares=[AllocationShare(center_id=k, amount=v) for k, v in sorted(amounts.items())],
        version=version,
    )


@router.get("/centers", responses=TENANT_ERRORS)
def list_analytic_centers(
    tenant: EntriesRead,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=200)] = 200,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AnalyticCenterPage:
    require_enabled_module(db, tenant.company_id, Module.ANALYTICS)
    centers = list_centers(db, tenant.user, tenant.company_id, limit=limit, offset=offset)
    return AnalyticCenterPage(
        items=[AnalyticCenterOut(id=c.id, code=c.code, label=c.label) for c in centers],
        limit=limit,
        offset=offset,
    )


@router.post("/centers", status_code=status.HTTP_201_CREATED, responses=WRITE_ERRORS)
def create_analytic_center(
    tenant: EntriesWrite, db: DbSession, body: AnalyticCenterCreate
) -> AnalyticCenterCreated:
    """Ajoute un centre (code unique dans le dossier) ; audité."""
    require_enabled_module(db, tenant.company_id, Module.ANALYTICS)
    center_id = create_center(db, tenant.user, tenant.company_id, code=body.code, label=body.label)
    db.commit()
    return AnalyticCenterCreated(id=center_id)


@router.get("/axes", responses=TENANT_ERRORS)
def list_analytic_axes(
    tenant: EntriesRead,
    db: DbSession,
    active_only: bool = False,
    limit: Annotated[int, Query(ge=1, le=200)] = 200,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AnalyticAxisPage:
    """Catalogue des axes (identité) ; sans ventilation ni cumul de montants."""
    require_enabled_module(db, tenant.company_id, Module.ANALYTICS)
    axes = list_axes(
        db,
        tenant.user,
        tenant.company_id,
        active_only=active_only,
        limit=limit,
        offset=offset,
    )
    return AnalyticAxisPage(
        items=[
            AnalyticAxisOut(id=a.id, code=a.code, label=a.label, is_active=a.is_active)
            for a in axes
        ],
        limit=limit,
        offset=offset,
    )


@router.post("/axes", status_code=status.HTTP_201_CREATED, responses=WRITE_ERRORS)
def create_analytic_axis(
    tenant: EntriesWrite, db: DbSession, body: AnalyticAxisCreate
) -> AnalyticAxisCreated:
    """Ajoute un axe (code normalisé unique dans le dossier) ; audité."""
    require_enabled_module(db, tenant.company_id, Module.ANALYTICS)
    axis_id = create_axis(db, tenant.user, tenant.company_id, code=body.code, label=body.label)
    db.commit()
    return AnalyticAxisCreated(id=axis_id)


@router.get("/totals", responses=TENANT_ERRORS)
def analytic_totals(
    tenant: EntriesRead, db: DbSession, fiscal_year_id: uuid.UUID
) -> list[CenterTotalOut]:
    """Solde signé (débit - crédit) des seules lignes ventilées de l'exercice."""
    require_enabled_module(db, tenant.company_id, Module.ANALYTICS)
    rows = read_center_totals(db, tenant.user, tenant.company_id, fiscal_year_id)
    return [
        CenterTotalOut(center_id=r.center_id, code=r.code, label=r.label, amount=r.amount)
        for r in rows
    ]


@router.get("/lines", responses=TENANT_ERRORS)
def list_analytic_lines(
    tenant: EntriesRead,
    db: DbSession,
    fiscal_year_id: uuid.UUID,
    pending_only: bool = False,
    axis_id: Annotated[
        uuid.UUID | None,
        Query(description="Statut de ventilation sur cet axe ; par centre si absent"),
    ] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AllocableLinePage:
    """Lignes validées des comptes de charges (6) et de produits (7)."""
    require_enabled_module(db, tenant.company_id, Module.ANALYTICS)
    page = list_allocable_lines(
        db,
        tenant.user,
        tenant.company_id,
        fiscal_year_id,
        pending_only=pending_only,
        axis_id=axis_id,
        limit=limit,
        offset=offset,
    )
    return AllocableLinePage(
        items=[AllocableLineOut.model_validate(i, from_attributes=True) for i in page.items],
        total=page.total,
        limit=limit,
        offset=offset,
    )


@router.get("/lines/{line_id}/allocation", responses=TENANT_ERRORS)
def get_line_allocation(tenant: EntriesRead, db: DbSession, line_id: uuid.UUID) -> AllocationOut:
    require_enabled_module(db, tenant.company_id, Module.ANALYTICS)
    amounts = read_allocation(db, tenant.user, tenant.company_id, line_id)
    return _shares(line_id, amounts, current_version(db, tenant.company_id, line_id))


@router.post(
    "/lines/{line_id}/allocation", status_code=status.HTTP_201_CREATED, responses=WRITE_ERRORS
)
def allocate_line(
    tenant: EntriesWrite, db: DbSession, line_id: uuid.UUID, body: AllocationRequest
) -> AllocationOut:
    """Ventile une ligne validée au prorata des poids (montant conservé exactement)."""
    require_enabled_module(db, tenant.company_id, Module.ANALYTICS)
    amounts = record_allocation(db, tenant.user, tenant.company_id, line_id, weights=_weights(body))
    db.commit()
    return _shares(line_id, amounts)


@router.post(
    "/lines/{line_id}/allocation/corrections",
    status_code=status.HTTP_201_CREATED,
    responses=WRITE_ERRORS,
)
def correct_line_allocation(
    tenant: EntriesWrite, db: DbSession, line_id: uuid.UUID, body: AllocationCorrectionRequest
) -> AllocationOut:
    """Corrige une ventilation (nouvelle version motivée, auditée ; l'initiale est conservée)."""
    require_enabled_module(db, tenant.company_id, Module.ANALYTICS)
    version, amounts = correct_allocation(
        db,
        tenant.user,
        tenant.company_id,
        line_id,
        weights=_weights(body),
        reason=body.reason,
        expected_version=body.expected_version,
    )
    db.commit()
    return _shares(line_id, amounts, version)
