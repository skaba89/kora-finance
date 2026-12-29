"""Saisie en langage naturel (assistant IA, lot 7G).

L'IA ne fait que proposer les paramètres de la saisie guidée à partir d'une phrase ;
Kora les contrôle. Le résultat pré-remplit le formulaire guidé : rien n'est écrit en
comptabilité par ces routes."""

import uuid
from typing import Any, Literal

from fastapi import APIRouter, status
from pydantic import BaseModel, Field

from kora.accounting import ai_guided as service
from kora.accounting.guided import Operation
from kora.api.v1.common import TENANT_ERRORS, WRITE_ERRORS, Money, RequestBody
from kora.auth.deps import Ctx, DbSession
from kora.core.errors import ErrorResponse
from kora.models.ai import AiGuidedDraft
from kora.tenancy.deps import EntriesWrite
from kora.worker import tasks
from kora.worker.enqueue import enqueue

router = APIRouter(prefix="/companies/{company_id}", tags=["assistant IA"])


class GuidedDraftAccounts(BaseModel):
    nature: str | None
    treasury: str | None
    target_treasury: str | None
    party: str | None


class GuidedDraftResult(BaseModel):
    """Paramètres contrôlés par Kora, à vérifier par la personne avant tout envoi."""

    operation: Operation
    entry_date: str | None = Field(description="Date ISO, seulement si écrite dans la phrase")
    amount: Money | None = Field(description="Montant TTC en unités mineures, lu dans la phrase")
    nature_account_id: uuid.UUID | None
    treasury_account_id: uuid.UUID | None
    target_treasury_account_id: uuid.UUID | None
    party_account_id: uuid.UUID | None
    vat_included: bool
    label: str | None
    reference: str | None
    understood_as: str
    accounts: GuidedDraftAccounts = Field(description="Comptes choisis (numéro — libellé)")
    checks: list[str]


class GuidedDraftOut(BaseModel):
    id: uuid.UUID
    text: str
    status: Literal["pending", "succeeded", "failed", "expired"]
    result: GuidedDraftResult | None
    error_code: str | None
    model: str | None
    created_at: str
    completed_at: str | None

    @classmethod
    def of(cls, row: AiGuidedDraft) -> "GuidedDraftOut":
        return cls(
            id=row.id,
            text=row.text,
            status="expired" if service.is_stale(row) else row.status,
            result=GuidedDraftResult.model_validate(row.result) if row.result else None,
            error_code=row.error_code,
            model=row.model,
            created_at=row.created_at.isoformat(),
            completed_at=row.completed_at.isoformat() if row.completed_at else None,
        )


class GuidedDraftIn(RequestBody):
    text: str = Field(min_length=1, max_length=500)


_ASK_ERRORS: dict[int | str, dict[str, Any]] = {
    **WRITE_ERRORS,
    429: {"model": ErrorResponse},
    503: {"model": ErrorResponse},
}


@router.post("/ai/guided-drafts", status_code=status.HTTP_202_ACCEPTED, responses=_ASK_ERRORS)
def create_guided_draft(
    body: GuidedDraftIn, tenant: EntriesWrite, db: DbSession, ctx: Ctx
) -> GuidedDraftOut:
    """Décrit une opération en une phrase (tâche de fond). L'IA propose les paramètres
    de la saisie guidée ; Kora les contrôle. Aucune écriture n'est créée."""
    row = service.request(
        db,
        company_id=tenant.company_id,
        user_id=tenant.user.id,
        ip_address=ctx.ip_address,
        text=body.text,
    )
    enqueue(tasks.draft_guided_entry, str(tenant.company_id), str(row.id))
    return GuidedDraftOut.of(row)


@router.get("/ai/guided-drafts", responses=TENANT_ERRORS)
def list_guided_drafts(tenant: EntriesWrite, db: DbSession) -> list[GuidedDraftOut]:
    """Vingt dernières demandes de la personne connectée dans ce dossier."""
    return [GuidedDraftOut.of(r) for r in service.history(db, tenant.company_id, tenant.user.id)]


@router.get("/ai/guided-drafts/{draft_id}", responses=TENANT_ERRORS)
def get_guided_draft(draft_id: uuid.UUID, tenant: EntriesWrite, db: DbSession) -> GuidedDraftOut:
    return GuidedDraftOut.of(service.get(db, tenant.company_id, tenant.user.id, draft_id))
