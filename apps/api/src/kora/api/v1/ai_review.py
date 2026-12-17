"""Revue commentée du dossier (assistant IA, lot 7E).

L'IA commente les constats de la revue automatique (L5a) : codes de règle, gravité et
nombre seulement, sans écriture, ni tiers, ni montant ; son texte ne contient aucun
chiffre. Lecture seule."""

import uuid
from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, status
from pydantic import BaseModel, Field

from kora.accounting import ai_review as service
from kora.accounting import review
from kora.api.v1.common import TENANT_ERRORS, WRITE_ERRORS, RequestBody
from kora.auth.deps import Ctx, DbSession
from kora.core.errors import ErrorResponse
from kora.models.ai import AiReviewCommentary
from kora.tenancy.deps import EntriesRead
from kora.worker import tasks
from kora.worker.enqueue import enqueue

router = APIRouter(prefix="/companies/{company_id}", tags=["assistant IA"])


class CommentedFindingOut(BaseModel):
    rule: review.Rule
    severity: review.Severity
    count: int


class CommentaryItemOut(BaseModel):
    rule: review.Rule
    comment: str
    action: str


class CommentaryOut(BaseModel):
    summary: str
    items: list[CommentaryItemOut] = Field(description="Du plus prioritaire au moins prioritaire")


class ReviewCommentaryOut(BaseModel):
    id: uuid.UUID
    fiscal_year_id: uuid.UUID
    date_from: date
    date_to: date
    status: Literal["pending", "succeeded", "failed", "expired"]
    findings: list[CommentedFindingOut] = Field(
        description="Constats commentés, figés au moment de la demande"
    )
    commentary: CommentaryOut | None
    error_code: str | None
    model: str | None
    created_at: str
    completed_at: str | None

    @classmethod
    def of(cls, row: AiReviewCommentary) -> "ReviewCommentaryOut":
        return cls(
            id=row.id,
            fiscal_year_id=row.fiscal_year_id,
            date_from=row.date_from,
            date_to=row.date_to,
            status="expired" if service.is_stale(row) else row.status,
            findings=[CommentedFindingOut.model_validate(f) for f in row.review["findings"]],
            commentary=CommentaryOut.model_validate(row.commentary) if row.commentary else None,
            error_code=row.error_code,
            model=row.model,
            created_at=row.created_at.isoformat(),
            completed_at=row.completed_at.isoformat() if row.completed_at else None,
        )


class ReviewCommentaryIn(RequestBody):
    fiscal_year_id: uuid.UUID
    date_from: date | None = None
    date_to: date | None = None


_ASK_ERRORS: dict[int | str, dict[str, Any]] = {
    **WRITE_ERRORS,
    429: {"model": ErrorResponse},
    503: {"model": ErrorResponse},
}


@router.post("/ai/review-commentaries", status_code=status.HTTP_202_ACCEPTED, responses=_ASK_ERRORS)
def request_review_commentary(
    body: ReviewCommentaryIn, tenant: EntriesRead, db: DbSession, ctx: Ctx
) -> ReviewCommentaryOut:
    """Demande à l'IA de commenter la revue automatique de la période (tâche de fond).
    Seuls les codes de règle, leur gravité et leur nombre lui sont transmis."""
    requested = service.request(
        db,
        company_id=tenant.company_id,
        user_id=tenant.user.id,
        ip_address=ctx.ip_address,
        fiscal_year_id=body.fiscal_year_id,
        date_from=body.date_from,
        date_to=body.date_to,
    )
    if requested.enqueue:
        enqueue(tasks.comment_review, str(tenant.company_id), str(requested.commentary.id))
    return ReviewCommentaryOut.of(requested.commentary)


@router.get("/ai/review-commentaries/latest", responses={**TENANT_ERRORS, 422: TENANT_ERRORS[404]})
def latest_review_commentary(
    tenant: EntriesRead,
    db: DbSession,
    fiscal_year_id: uuid.UUID,
    date_from: date | None = None,
    date_to: date | None = None,
) -> ReviewCommentaryOut | None:
    """Dernier commentaire demandé pour cette période exacte, ou null."""
    row = service.latest(db, tenant.company_id, fiscal_year_id, date_from, date_to)
    return ReviewCommentaryOut.of(row) if row is not None else None
