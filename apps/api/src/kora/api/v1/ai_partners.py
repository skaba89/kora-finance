"""Fiche tiers depuis un texte collé (assistant IA, lot 7I).

L'IA ne fait que recopier les coordonnées d'un texte collé ; Kora les contrôle et
signale les doublons possibles. Le résultat pré-remplit le formulaire « Nouveau tier » :
aucune fiche n'est créée par ces routes."""

import uuid
from typing import Any, Literal

from fastapi import APIRouter, status
from pydantic import BaseModel, Field

from kora.api.v1.common import TENANT_ERRORS, WRITE_ERRORS, RequestBody
from kora.auth.deps import Ctx, DbSession
from kora.core.errors import ErrorResponse
from kora.models.ai import AiPartnerDraft
from kora.partners import ai_drafts as service
from kora.tenancy.deps import PartnersManage
from kora.worker import tasks
from kora.worker.enqueue import enqueue

router = APIRouter(prefix="/companies/{company_id}", tags=["assistant IA"])


class PartnerDuplicate(BaseModel):
    id: uuid.UUID
    name: str


class PartnerDraftResult(BaseModel):
    """Fiche contrôlée par Kora, à vérifier par la personne avant tout enregistrement."""

    name: str | None
    is_client: bool
    is_supplier: bool
    contact_name: str | None
    phone: str | None
    email: str | None
    address: str | None
    tax_id: str | None
    rccm: str | None
    understood_as: str
    checks: list[str]
    duplicates: list[PartnerDuplicate] = Field(
        description="Tiers actifs du dossier au même nom, e-mail ou téléphone"
    )


class PartnerDraftOut(BaseModel):
    id: uuid.UUID
    text: str
    status: Literal["pending", "succeeded", "failed", "expired"]
    result: PartnerDraftResult | None
    error_code: str | None
    model: str | None
    created_at: str
    completed_at: str | None

    @classmethod
    def of(cls, row: AiPartnerDraft) -> "PartnerDraftOut":
        return cls(
            id=row.id,
            text=row.text,
            status="expired" if service.is_stale(row) else row.status,
            result=PartnerDraftResult.model_validate(row.result) if row.result else None,
            error_code=row.error_code,
            model=row.model,
            created_at=row.created_at.isoformat(),
            completed_at=row.completed_at.isoformat() if row.completed_at else None,
        )


class PartnerDraftIn(RequestBody):
    text: str = Field(min_length=1, max_length=1000)


_ASK_ERRORS: dict[int | str, dict[str, Any]] = {
    **WRITE_ERRORS,
    429: {"model": ErrorResponse},
    503: {"model": ErrorResponse},
}


@router.post("/ai/partner-drafts", status_code=status.HTTP_202_ACCEPTED, responses=_ASK_ERRORS)
def create_partner_draft(
    body: PartnerDraftIn, tenant: PartnersManage, db: DbSession, ctx: Ctx
) -> PartnerDraftOut:
    """Colle un texte (signature, en-tête, carte de visite) : tâche de fond. L'IA
    recopie les coordonnées ; Kora les contrôle. Aucune fiche n'est créée."""
    row = service.request(
        db,
        company_id=tenant.company_id,
        user_id=tenant.user.id,
        ip_address=ctx.ip_address,
        text=body.text,
    )
    enqueue(tasks.draft_partner, str(tenant.company_id), str(row.id))
    return PartnerDraftOut.of(row)


@router.get("/ai/partner-drafts", responses=TENANT_ERRORS)
def list_partner_drafts(tenant: PartnersManage, db: DbSession) -> list[PartnerDraftOut]:
    """Vingt dernières demandes de la personne connectée dans ce dossier."""
    return [PartnerDraftOut.of(r) for r in service.history(db, tenant.company_id, tenant.user.id)]


@router.get("/ai/partner-drafts/{draft_id}", responses=TENANT_ERRORS)
def get_partner_draft(
    draft_id: uuid.UUID, tenant: PartnersManage, db: DbSession
) -> PartnerDraftOut:
    return PartnerDraftOut.of(service.get(db, tenant.company_id, tenant.user.id, draft_id))
