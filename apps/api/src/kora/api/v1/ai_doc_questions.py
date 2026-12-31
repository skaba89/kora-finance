"""Questions sur les pièces du dossier (assistant IA, lot A09).

Kora cherche lui-même les passages pertinents dans le texte reconnu des pièces
(recherche plein texte) ; l'IA ne voit que ces passages et répond en les citant. Kora
contrôle les citations et les chiffres. Lecture seule : rien n'est modifié."""

import uuid
from typing import Any, Literal

from fastapi import APIRouter, status
from pydantic import BaseModel, Field

from kora.api.v1.common import TENANT_ERRORS, WRITE_ERRORS, RequestBody
from kora.attachments import ai_questions as service
from kora.auth.deps import Ctx, DbSession
from kora.core.errors import ErrorResponse
from kora.models.ai import AiDocQuestion
from kora.tenancy.deps import EntriesRead
from kora.worker import tasks
from kora.worker.enqueue import enqueue

router = APIRouter(prefix="/companies/{company_id}", tags=["assistant IA"])


class DocCitation(BaseModel):
    ref: str
    attachment_id: uuid.UUID
    entry_id: uuid.UUID
    filename: str
    excerpt: str = Field(description="Passage de la pièce montré à l'IA")


class DocAnswerResult(BaseModel):
    """Réponse contrôlée par Kora ; `answer` est null si rien n'a été trouvé ou si la
    réponse de l'IA a été écartée (voir `checks`)."""

    answer: str | None
    citations: list[DocCitation]
    checks: list[str]


class DocQuestionOut(BaseModel):
    id: uuid.UUID
    question: str
    status: Literal["pending", "succeeded", "failed", "expired"]
    result: DocAnswerResult | None
    error_code: str | None
    model: str | None
    created_at: str
    completed_at: str | None

    @classmethod
    def of(cls, row: AiDocQuestion) -> "DocQuestionOut":
        return cls(
            id=row.id,
            question=row.question,
            status="expired" if service.is_stale(row) else row.status,
            result=DocAnswerResult.model_validate(row.result) if row.result else None,
            error_code=row.error_code,
            model=row.model,
            created_at=row.created_at.isoformat(),
            completed_at=row.completed_at.isoformat() if row.completed_at else None,
        )


class DocQuestionIn(RequestBody):
    question: str = Field(min_length=1, max_length=500)


_ASK_ERRORS: dict[int | str, dict[str, Any]] = {
    **WRITE_ERRORS,
    429: {"model": ErrorResponse},
    503: {"model": ErrorResponse},
}


@router.post("/ai/doc-questions", status_code=status.HTTP_202_ACCEPTED, responses=_ASK_ERRORS)
def create_doc_question(
    body: DocQuestionIn, tenant: EntriesRead, db: DbSession, ctx: Ctx
) -> DocQuestionOut:
    """Pose une question sur les pièces du dossier : tâche de fond. Kora cherche les
    passages, l'IA répond en les citant, Kora contrôle. Rien n'est modifié."""
    row = service.request(
        db,
        company_id=tenant.company_id,
        user_id=tenant.user.id,
        ip_address=ctx.ip_address,
        question=body.question,
    )
    enqueue(tasks.answer_doc_question, str(tenant.company_id), str(row.id))
    return DocQuestionOut.of(row)


@router.get("/ai/doc-questions", responses=TENANT_ERRORS)
def list_doc_questions(tenant: EntriesRead, db: DbSession) -> list[DocQuestionOut]:
    """Vingt dernières questions de la personne connectée dans ce dossier."""
    return [DocQuestionOut.of(r) for r in service.history(db, tenant.company_id, tenant.user.id)]


@router.get("/ai/doc-questions/{question_id}", responses=TENANT_ERRORS)
def get_doc_question(question_id: uuid.UUID, tenant: EntriesRead, db: DbSession) -> DocQuestionOut:
    return DocQuestionOut.of(service.get(db, tenant.company_id, tenant.user.id, question_id))
