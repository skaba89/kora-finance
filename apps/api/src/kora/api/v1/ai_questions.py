"""Questions en langage naturel sur les chiffres du dossier (assistant IA, lot 7D).

L'IA ne fait que traduire la question en un indicateur d'un catalogue fermé ; les
chiffres sont calculés par Kora sur les écritures validées. Lecture seule."""

import uuid
from typing import Any, Literal

from fastapi import APIRouter, status
from pydantic import BaseModel, Field

from kora.accounting import ai_questions as service
from kora.ai.questions import Metric
from kora.api.v1.common import TENANT_ERRORS, WRITE_ERRORS, RequestBody, SignedMoney
from kora.auth.deps import Ctx, DbSession
from kora.core.errors import ErrorResponse
from kora.models.ai import AiQuestion
from kora.tenancy.deps import EntriesRead
from kora.worker import tasks
from kora.worker.enqueue import enqueue

router = APIRouter(prefix="/companies/{company_id}", tags=["assistant IA"])


class AnswerDetail(BaseModel):
    number: str
    label: str
    amount: SignedMoney


class AnswerOut(BaseModel):
    metric: Metric
    understood_as: str
    date_from: str | None = Field(description="Début de période ; null pour un solde à une date")
    date_to: str
    fiscal_year_start: str
    fiscal_year_end: str
    account_prefix: str | None
    value: SignedMoney = Field(description="Valeur calculée par Kora, unités mineures")
    debit: SignedMoney | None
    credit: SignedMoney | None
    currency: str
    details: list[AnswerDetail] = Field(description="Principaux comptes (10 au plus)")
    accounts_count: int
    checks: list[str]


class QuestionOut(BaseModel):
    id: uuid.UUID
    question: str
    status: Literal["pending", "succeeded", "failed", "expired"]
    understood_as: str | None = Field(description="Ce que l'IA a compris (plan), le cas échéant")
    answer: AnswerOut | None
    error_code: str | None
    model: str | None
    created_at: str
    completed_at: str | None

    @classmethod
    def of(cls, row: AiQuestion) -> "QuestionOut":
        plan = row.plan or {}
        return cls(
            id=row.id,
            question=row.question,
            status="expired" if service.is_stale(row) else row.status,
            understood_as=plan.get("understood_as"),
            answer=AnswerOut.model_validate(row.answer) if row.answer else None,
            error_code=row.error_code,
            model=row.model,
            created_at=row.created_at.isoformat(),
            completed_at=row.completed_at.isoformat() if row.completed_at else None,
        )


class QuestionIn(RequestBody):
    question: str = Field(min_length=1, max_length=500)


_ASK_ERRORS: dict[int | str, dict[str, Any]] = {
    **WRITE_ERRORS,
    429: {"model": ErrorResponse},
    503: {"model": ErrorResponse},
}


@router.post("/ai/questions", status_code=status.HTTP_202_ACCEPTED, responses=_ASK_ERRORS)
def ask_question(body: QuestionIn, tenant: EntriesRead, db: DbSession, ctx: Ctx) -> QuestionOut:
    """Pose une question sur les chiffres du dossier (tâche de fond). L'IA choisit un
    indicateur ; Kora calcule la réponse sur les écritures validées."""
    row = service.request(
        db,
        company_id=tenant.company_id,
        user_id=tenant.user.id,
        ip_address=ctx.ip_address,
        question=body.question,
    )
    enqueue(tasks.answer_question, str(tenant.company_id), str(row.id))
    return QuestionOut.of(row)


@router.get("/ai/questions", responses=TENANT_ERRORS)
def list_questions(tenant: EntriesRead, db: DbSession) -> list[QuestionOut]:
    """Vingt dernières questions de la personne connectée dans ce dossier."""
    return [QuestionOut.of(r) for r in service.history(db, tenant.company_id, tenant.user.id)]


@router.get("/ai/questions/{question_id}", responses=TENANT_ERRORS)
def get_question(question_id: uuid.UUID, tenant: EntriesRead, db: DbSession) -> QuestionOut:
    return QuestionOut.of(service.get(db, tenant.company_id, tenant.user.id, question_id))
