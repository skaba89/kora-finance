"""Pièces justificatives des écritures : envoi, liste, téléchargement, retrait.

Le fichier est envoyé brut dans le corps de la requête (pas de multipart) ; le corps
est lu par morceaux et refusé dès qu'il dépasse la taille maximale.
"""

import uuid
from datetime import date, datetime
from typing import Annotated, Any, Literal
from urllib.parse import quote

from fastapi import APIRouter, Query, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from kora.accounting import ai_apply
from kora.accounting.entries import Actor
from kora.ai import automation
from kora.ai import proposals as proposals_service
from kora.ai import reading as reading_service
from kora.api.v1.common import TENANT_ERRORS, WRITE_ERRORS, Money
from kora.api.v1.guided import GuidedIn
from kora.attachments import service
from kora.auth.deps import Ctx, DbSession
from kora.core.config import get_settings
from kora.core.errors import ErrorResponse
from kora.models.ai import AiProposal, AttachmentReading
from kora.models.attachments import Attachment, AttachmentType
from kora.tenancy.deps import EntriesRead, EntriesWrite, TenantContext
from kora.worker import tasks
from kora.worker.enqueue import enqueue

router = APIRouter(prefix="/companies/{company_id}", tags=["pièces justificatives"])


class AttachmentOut(BaseModel):
    id: uuid.UUID
    entry_id: uuid.UUID
    filename: str
    content_type: AttachmentType
    size_bytes: int
    sha256: str
    created_at: datetime

    @classmethod
    def of(cls, attachment: Attachment) -> "AttachmentOut":
        return cls.model_validate(attachment, from_attributes=True)


def _actor(tenant: TenantContext, ctx: Ctx) -> Actor:
    return Actor(tenant.company_id, tenant.user.id, ctx)


async def _read_body(request: Request) -> bytes:
    limit = get_settings().attachment_max_bytes
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > limit:
        raise service.too_large()
    chunks: list[bytes] = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > limit:
            raise service.too_large()
        chunks.append(chunk)
    return b"".join(chunks)


_UPLOAD_BODY: dict[str, Any] = {
    "requestBody": {
        "required": True,
        "description": f"Contenu brut du fichier ({service.ACCEPTED_FORMATS})",
        "content": {
            media.value: {"schema": {"type": "string", "format": "binary"}}
            for media in AttachmentType
        },
    }
}


@router.post(
    "/entries/{entry_id}/attachments",
    status_code=status.HTTP_201_CREATED,
    openapi_extra=_UPLOAD_BODY,
    responses={
        **WRITE_ERRORS,
        200: {"model": AttachmentOut, "description": "Fichier déjà attaché (réessai)"},
        413: {"model": ErrorResponse},
    },
)
async def add_attachment(
    tenant: EntriesWrite,
    db: DbSession,
    ctx: Ctx,
    entry_id: uuid.UUID,
    filename: Annotated[str, Query(min_length=1, max_length=255)],
    request: Request,
    response: Response,
) -> AttachmentOut:
    content = await _read_body(request)
    added = await run_in_threadpool(
        service.add, db, _actor(tenant, ctx), entry_id, filename, content
    )
    if not added.created:
        response.status_code = status.HTTP_200_OK
    else:
        # 7F : lecture puis proposition automatiques si le dossier l'a voulu (au mieux).
        await run_in_threadpool(
            automation.after_attachment_added,
            db,
            company_id=tenant.company_id,
            user_id=tenant.user.id,
            ip_address=ctx.ip_address,
            attachment_id=added.attachment.id,
        )
    return AttachmentOut.of(added.attachment)


@router.get("/entries/{entry_id}/attachments", responses=TENANT_ERRORS)
def list_attachments(
    tenant: EntriesRead, db: DbSession, entry_id: uuid.UUID
) -> list[AttachmentOut]:
    return [AttachmentOut.of(a) for a in service.list_for_entry(db, tenant.company_id, entry_id)]


_FILE: dict[int | str, dict[str, Any]] = {
    200: {
        "content": {
            media.value: {"schema": {"type": "string", "format": "binary"}}
            for media in AttachmentType
        },
        "description": "Contenu de la pièce",
    },
    **TENANT_ERRORS,
    409: {"model": ErrorResponse},
    503: {"model": ErrorResponse},
}


@router.get("/attachments/{attachment_id}/content", response_class=Response, responses=_FILE)
def attachment_content(
    tenant: EntriesRead,
    db: DbSession,
    attachment_id: uuid.UUID,
    disposition: Literal["inline", "attachment"] = "attachment",
) -> Response:
    attachment, content = service.read(db, tenant.company_id, attachment_id)
    return Response(
        content=content,
        media_type=attachment.content_type,
        headers={
            "Content-Disposition": (
                f'{disposition}; filename="{quote(attachment.filename)}"; '
                f"filename*=UTF-8''{quote(attachment.filename)}"
            ),
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


class ReadingSuggestions(BaseModel):
    dates: list[str]
    # Montants en chaînes de chiffres (unités mineures, jamais de flottant).
    amounts: list[str]
    # Préfixes SYSCOHADA candidats (heuristique) — jamais appliqués automatiquement.
    # Défaut vide : lectures antérieures sans la clé restent lisibles.
    accounts: list[str] = []


class ReadingOut(BaseModel):
    """Lecture assistée d'une pièce (7A) : texte reconnu et SUGGESTIONS, jamais appliquées."""

    attachment_id: uuid.UUID
    status: Literal["pending", "succeeded", "failed"]
    text: str | None
    text_truncated: bool
    pages: int | None
    confidence_pct: int | None
    suggestions: ReadingSuggestions | None
    error_code: str | None
    created_at: datetime
    completed_at: datetime | None

    @classmethod
    def of(cls, reading: AttachmentReading) -> "ReadingOut":
        return cls.model_validate(reading, from_attributes=True)


_READING_ERRORS: dict[int | str, dict[str, Any]] = {
    **WRITE_ERRORS,
    200: {"model": ReadingOut, "description": "Lecture déjà faite ou en cours"},
    503: {"model": ErrorResponse},
}


@router.post(
    "/attachments/{attachment_id}/reading",
    status_code=status.HTTP_202_ACCEPTED,
    responses=_READING_ERRORS,
)
def request_reading(
    tenant: EntriesWrite, db: DbSession, ctx: Ctx, attachment_id: uuid.UUID, response: Response
) -> ReadingOut:
    """Demande la lecture de la pièce par la passerelle IA DSIG (traitement en tâche de
    fond). Le résultat est une suggestion : aucune écriture n'est modifiée."""
    requested = reading_service.request(
        db,
        company_id=tenant.company_id,
        user_id=tenant.user.id,
        ip_address=ctx.ip_address,
        attachment_id=attachment_id,
    )
    if requested.enqueue:
        enqueue(tasks.read_attachment, str(tenant.company_id), str(requested.reading.id))
    else:
        response.status_code = status.HTTP_200_OK
    return ReadingOut.of(requested.reading)


@router.get("/attachments/{attachment_id}/reading", responses=TENANT_ERRORS)
def get_reading(tenant: EntriesRead, db: DbSession, attachment_id: uuid.UUID) -> ReadingOut:
    return ReadingOut.of(reading_service.get(db, tenant.company_id, attachment_id))


class ProposalCheck(BaseModel):
    code: str
    message: str


class ProposalFields(BaseModel):
    """Champs proposés (lot 7B) : à vérifier, jamais appliqués sans confirmation."""

    operation: Literal["FACTURE_FOURNISSEUR", "ACHAT_COMPTANT"] | None
    entry_date: date | None
    amount: Money | None
    amount_ht: Money | None
    amount_vat: Money | None
    vat_included: bool
    nature_code: str | None
    supplier_name: str | None
    reference: str | None
    label: str | None
    confidence: Literal["high", "medium", "low"]
    explanation: str
    checks: list[ProposalCheck]


class ProposalOut(BaseModel):
    attachment_id: uuid.UUID
    status: Literal["pending", "succeeded", "failed"]
    proposal: ProposalFields | None
    error_code: str | None
    model: str | None
    applied_at: datetime | None
    created_at: datetime
    completed_at: datetime | None

    @classmethod
    def of(cls, row: AiProposal) -> "ProposalOut":
        return cls.model_validate(row, from_attributes=True)


_PROPOSAL_ERRORS: dict[int | str, dict[str, Any]] = {
    **WRITE_ERRORS,
    200: {"model": ProposalOut, "description": "Proposition déjà faite ou en cours"},
    429: {"model": ErrorResponse},
    503: {"model": ErrorResponse},
}


@router.post(
    "/attachments/{attachment_id}/ai-proposal",
    status_code=status.HTTP_202_ACCEPTED,
    responses=_PROPOSAL_ERRORS,
)
def request_proposal(
    tenant: EntriesWrite, db: DbSession, ctx: Ctx, attachment_id: uuid.UUID, response: Response
) -> ProposalOut:
    """Demande à l'assistant IA une proposition d'écriture à partir du texte reconnu de
    la pièce (tâche de fond). Rien n'est enregistré en comptabilité."""
    requested = proposals_service.request(
        db,
        company_id=tenant.company_id,
        user_id=tenant.user.id,
        ip_address=ctx.ip_address,
        attachment_id=attachment_id,
    )
    if requested.enqueue:
        enqueue(tasks.propose_from_attachment, str(tenant.company_id), str(requested.proposal.id))
    else:
        response.status_code = status.HTTP_200_OK
    return ProposalOut.of(requested.proposal)


@router.get("/attachments/{attachment_id}/ai-proposal", responses=TENANT_ERRORS)
def get_proposal(tenant: EntriesRead, db: DbSession, attachment_id: uuid.UUID) -> ProposalOut:
    return ProposalOut.of(proposals_service.get(db, tenant.company_id, attachment_id))


class ProposalApplied(BaseModel):
    entry_id: uuid.UUID


@router.post("/attachments/{attachment_id}/ai-proposal/apply", responses=WRITE_ERRORS)
def apply_proposal(
    tenant: EntriesWrite, db: DbSession, ctx: Ctx, attachment_id: uuid.UUID, body: GuidedIn
) -> ProposalApplied:
    """Remplace le brouillon de l'écriture de la pièce par les champs **confirmés par
    l'utilisateur** (pré-remplis par la proposition). Écriture validée : refusée."""
    entry = ai_apply.apply(db, _actor(tenant, ctx), attachment_id, body.data())
    return ProposalApplied(entry_id=entry.id)


@router.delete(
    "/attachments/{attachment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=WRITE_ERRORS,
)
def remove_attachment(
    tenant: EntriesWrite, db: DbSession, ctx: Ctx, attachment_id: uuid.UUID
) -> None:
    service.remove(db, _actor(tenant, ctx), attachment_id)
