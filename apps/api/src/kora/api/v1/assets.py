"""Registre des immobilisations (V09c) : consultation, création et échéancier.

Le module « assets » doit être actif pour le dossier (désactivé par défaut,
activé par l'administration plateforme). Aucune écriture comptable n'est
générée : l'échéancier est un calcul linéaire en périodes complètes, sans
prorata temporis — méthode à valider par un expert-comptable guinéen.

P18 : proposition de cession (preview + trace d'audit) — jamais auto-postée.
"""

import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from kora.accounting.asset_creation import AssetInput, create_asset
from kora.accounting.asset_disposal import DisposalKind, DisposalProposal
from kora.accounting.asset_disposal_service import (
    DisposalRequest,
    preview_disposal,
    record_disposal_proposal,
)
from kora.accounting.asset_service import list_assets, read_asset_schedule
from kora.accounting.asset_summary import summarize_assets
from kora.accounting.limits import MAX_LINE_AMOUNT
from kora.api.v1.common import TENANT_ERRORS, WRITE_ERRORS, Money, RequestBody, SignedMoney
from kora.auth.deps import DbSession
from kora.models.assets import FixedAsset
from kora.tenancy.deps import EntriesRead, EntriesWrite
from kora.tenancy.module_config import require_enabled_module
from kora.tenancy.modules import Module

router = APIRouter(prefix="/companies/{company_id}/fixed-assets", tags=["immobilisations"])


class FixedAssetOut(BaseModel):
    id: uuid.UUID
    code: str
    label: str
    acquired_on: date
    currency: str
    cost: Money
    residual: Money
    periods: int


class FixedAssetPage(BaseModel):
    items: list[FixedAssetOut]
    limit: int
    offset: int


class AssetSummaryOut(BaseModel):
    currency: str
    count: int
    cost: Money
    residual: Money
    depreciable_base: Money


class SchedulePeriodOut(BaseModel):
    period: int
    expense: Money
    accumulated: Money
    carrying_amount: Money


class FixedAssetSchedule(BaseModel):
    asset: FixedAssetOut
    periods: list[SchedulePeriodOut]


class FixedAssetCreate(RequestBody):
    code: str = Field(min_length=1, max_length=64)
    label: str = Field(min_length=1, max_length=200)
    acquired_on: date
    cost: Money
    residual: Money
    periods: int = Field(ge=1, le=1200)


class FixedAssetCreated(BaseModel):
    id: uuid.UUID


def _out(asset: object) -> FixedAssetOut:
    return FixedAssetOut.model_validate(asset, from_attributes=True)


@router.get("", responses=TENANT_ERRORS)
def list_fixed_assets(
    tenant: EntriesRead,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> FixedAssetPage:
    """Registre trié par référence."""
    require_enabled_module(db, tenant.company_id, Module.ASSETS)
    assets = list_assets(db, tenant.user, tenant.company_id, limit=limit, offset=offset)
    return FixedAssetPage(items=[_out(a) for a in assets], limit=limit, offset=offset)


@router.get("/summary", responses=TENANT_ERRORS)
def fixed_assets_summary(tenant: EntriesRead, db: DbSession) -> list[AssetSummaryOut]:
    """Valeurs d'origine et bases amortissables par devise (pas d'amortissement réalisé)."""
    require_enabled_module(db, tenant.company_id, Module.ASSETS)
    return [
        AssetSummaryOut(
            currency=row.currency,
            count=row.count,
            cost=row.cost,
            residual=row.residual,
            depreciable_base=row.depreciable_base,
        )
        for row in summarize_assets(db, tenant.user, tenant.company_id)
    ]


@router.get("/{asset_id}/schedule", responses=TENANT_ERRORS)
def fixed_asset_schedule(
    tenant: EntriesRead, db: DbSession, asset_id: uuid.UUID
) -> FixedAssetSchedule:
    """Échéancier linéaire : dotation, cumul et valeur nette par période."""
    require_enabled_module(db, tenant.company_id, Module.ASSETS)
    # Le service autorise, lie le tenant et refuse un identifiant étranger (404).
    periods = read_asset_schedule(db, tenant.user, tenant.company_id, asset_id)
    asset = db.scalars(
        select(FixedAsset).where(
            FixedAsset.tenant_id == tenant.company_id, FixedAsset.id == asset_id
        )
    ).one()
    return FixedAssetSchedule(
        asset=_out(asset),
        periods=[
            SchedulePeriodOut(
                period=p.period,
                expense=p.expense,
                accumulated=p.accumulated,
                carrying_amount=p.carrying_amount,
            )
            for p in periods
        ],
    )


@router.post("", status_code=status.HTTP_201_CREATED, responses=WRITE_ERRORS)
def create_fixed_asset(
    tenant: EntriesWrite, db: DbSession, body: FixedAssetCreate
) -> FixedAssetCreated:
    """Inscrit une immobilisation au registre, sans écriture comptable."""
    require_enabled_module(db, tenant.company_id, Module.ASSETS)
    asset_id = create_asset(
        db,
        tenant.user,
        tenant.company_id,
        AssetInput(
            code=body.code,
            label=body.label,
            acquired_on=body.acquired_on,
            cost=body.cost,
            residual=body.residual,
            periods=body.periods,
        ),
    )
    db.commit()
    return FixedAssetCreated(id=asset_id)


class DisposalLineOut(BaseModel):
    role: str
    label: str
    suggested_accounts: list[str]
    debit: Money
    credit: Money
    note: str


class DisposalProposalOut(BaseModel):
    asset: FixedAssetOut
    disposed_on: date
    kind: Literal["current", "hao"]
    proceeds: Money
    completed_periods: int
    accumulated_depreciation: Money
    carrying_amount: Money
    result_amount: SignedMoney  # produit - VNA (positif = plus-value candidate)
    lines: list[DisposalLineOut]
    warnings: list[str]
    posting_disabled: bool
    recorded: bool = False


class DisposalIn(RequestBody):
    disposed_on: date
    proceeds: Money = Field(ge=0, le=MAX_LINE_AMOUNT)
    completed_periods: int = Field(ge=0, le=1200)
    kind: Literal["current", "hao"] = "current"
    note: Annotated[str | None, Field(max_length=500)] = None

    def request(self) -> DisposalRequest:
        return DisposalRequest(
            disposed_on=self.disposed_on,
            proceeds=self.proceeds,
            completed_periods=self.completed_periods,
            kind=DisposalKind(self.kind),
            note=self.note,
        )


def _proposal_out(
    asset: object,
    disposed_on: date,
    proposal: DisposalProposal,
    *,
    recorded: bool,
) -> DisposalProposalOut:
    return DisposalProposalOut(
        asset=_out(asset),
        disposed_on=disposed_on,
        kind=proposal.kind.value,
        proceeds=proposal.proceeds,
        completed_periods=proposal.completed_periods,
        accumulated_depreciation=proposal.accumulated_depreciation,
        carrying_amount=proposal.carrying_amount,
        result_amount=proposal.result_amount,
        lines=[
            DisposalLineOut(
                role=line.role.value,
                label=line.label,
                suggested_accounts=list(line.suggested_accounts),
                debit=line.debit,
                credit=line.credit,
                note=line.note,
            )
            for line in proposal.lines
        ],
        warnings=list(proposal.warnings),
        posting_disabled=proposal.posting_disabled,
        recorded=recorded,
    )


@router.post("/{asset_id}/disposal-preview", responses=WRITE_ERRORS)
def disposal_preview(
    tenant: EntriesRead, db: DbSession, asset_id: uuid.UUID, body: DisposalIn
) -> DisposalProposalOut:
    """Aperçu de cession : montants et lignes proposées, sans persistance."""
    require_enabled_module(db, tenant.company_id, Module.ASSETS)
    asset, proposal = preview_disposal(db, tenant.user, tenant.company_id, asset_id, body.request())
    return _proposal_out(asset, body.disposed_on, proposal, recorded=False)


@router.post(
    "/{asset_id}/disposal-proposals",
    status_code=status.HTTP_201_CREATED,
    responses=WRITE_ERRORS,
)
def create_disposal_proposal(
    tenant: EntriesWrite, db: DbSession, asset_id: uuid.UUID, body: DisposalIn
) -> DisposalProposalOut:
    """Enregistre la proposition dans l'audit ; aucune écriture comptable."""
    require_enabled_module(db, tenant.company_id, Module.ASSETS)
    asset, proposal = record_disposal_proposal(
        db, tenant.user, tenant.company_id, asset_id, body.request()
    )
    db.commit()
    return _proposal_out(asset, body.disposed_on, proposal, recorded=True)
