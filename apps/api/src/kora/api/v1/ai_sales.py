"""Facture ou devis depuis une phrase (assistant IA, lot 7H).

L'IA ne fait que proposer un brouillon de vente à partir d'une phrase (type, client et
taux de listes fermées, désignations, quantités et prix recopiés) ; Kora contrôle
chaque valeur. Le brouillon n'est créé que sur demande explicite de la personne, par le
service habituel des ventes : jamais émis, numéroté ni envoyé par ces routes."""

import uuid
from typing import Any, Literal

from fastapi import APIRouter, status
from pydantic import BaseModel, Field

from kora.accounting.entries import Actor
from kora.api.v1.common import TENANT_ERRORS, WRITE_ERRORS, Money, RequestBody
from kora.auth.deps import Ctx, DbSession
from kora.core.errors import ErrorResponse
from kora.models.ai import AiSalesDraft
from kora.sales import ai_drafts as service
from kora.tenancy.deps import SalesManage
from kora.worker import tasks
from kora.worker.enqueue import enqueue

router = APIRouter(prefix="/companies/{company_id}", tags=["assistant IA"])


class SalesDraftLine(BaseModel):
    label: str | None
    quantity: int | None = Field(
        description="Quantité en millièmes (2,5 = 2500), lue dans la phrase"
    )
    unit_price_ht: Money | None = Field(description="Prix unitaire HT en unités mineures")
    tax_rate_id: uuid.UUID | None
    tax_label: str | None
    checks: list[str]


class SalesDraftResult(BaseModel):
    """Brouillon proposé, contrôlé par Kora, à vérifier par la personne."""

    doc_kind: Literal["invoice", "quote"] | None
    partner_id: uuid.UUID | None
    partner_name: str | None
    due_on: str | None = Field(description="Échéance ISO, seulement si écrite dans la phrase")
    lines: list[SalesDraftLine]
    understood_as: str
    checks: list[str]
    complete: bool = Field(description="Vrai si le brouillon peut être créé sans formulaire")


class SalesDraftOut(BaseModel):
    id: uuid.UUID
    text: str
    status: Literal["pending", "succeeded", "failed", "expired"]
    result: SalesDraftResult | None
    error_code: str | None
    model: str | None
    applied_at: str | None
    document_id: uuid.UUID | None
    created_at: str
    completed_at: str | None

    @classmethod
    def of(cls, row: AiSalesDraft) -> "SalesDraftOut":
        return cls(
            id=row.id,
            text=row.text,
            status="expired" if service.is_stale(row) else row.status,
            result=SalesDraftResult.model_validate(row.result) if row.result else None,
            error_code=row.error_code,
            model=row.model,
            applied_at=row.applied_at.isoformat() if row.applied_at else None,
            document_id=row.document_id,
            created_at=row.created_at.isoformat(),
            completed_at=row.completed_at.isoformat() if row.completed_at else None,
        )


class SalesDraftIn(RequestBody):
    text: str = Field(min_length=1, max_length=500)


_ASK_ERRORS: dict[int | str, dict[str, Any]] = {
    **WRITE_ERRORS,
    429: {"model": ErrorResponse},
    503: {"model": ErrorResponse},
}


@router.post("/ai/sales-drafts", status_code=status.HTTP_202_ACCEPTED, responses=_ASK_ERRORS)
def create_sales_draft(
    body: SalesDraftIn, tenant: SalesManage, db: DbSession, ctx: Ctx
) -> SalesDraftOut:
    """Décrit une facture ou un devis en une phrase (tâche de fond). L'IA propose le
    brouillon ; Kora le contrôle. Aucun document n'est créé."""
    row = service.request(
        db,
        company_id=tenant.company_id,
        user_id=tenant.user.id,
        ip_address=ctx.ip_address,
        text=body.text,
    )
    enqueue(tasks.draft_sales_document, str(tenant.company_id), str(row.id))
    return SalesDraftOut.of(row)


@router.get("/ai/sales-drafts", responses=TENANT_ERRORS)
def list_sales_drafts(tenant: SalesManage, db: DbSession) -> list[SalesDraftOut]:
    """Vingt dernières demandes de la personne connectée dans ce dossier."""
    return [SalesDraftOut.of(r) for r in service.history(db, tenant.company_id, tenant.user.id)]


@router.get("/ai/sales-drafts/{draft_id}", responses=TENANT_ERRORS)
def get_sales_draft(draft_id: uuid.UUID, tenant: SalesManage, db: DbSession) -> SalesDraftOut:
    return SalesDraftOut.of(service.get(db, tenant.company_id, tenant.user.id, draft_id))


@router.post("/ai/sales-drafts/{draft_id}/apply", responses=WRITE_ERRORS)
def apply_sales_draft(
    draft_id: uuid.UUID, tenant: SalesManage, db: DbSession, ctx: Ctx
) -> SalesDraftOut:
    """Crée le brouillon de vente proposé (jamais émis, numéroté ni envoyé), une seule
    fois : un second appel renvoie le même brouillon. 409 si la proposition est
    incomplète (passer par le formulaire de création)."""
    row, _ = service.apply(db, Actor(tenant.company_id, tenant.user.id, ctx), draft_id)
    return SalesDraftOut.of(row)
