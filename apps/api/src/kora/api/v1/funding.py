"""Dossier de financement partageable (phase 6, lot L1).

Routes du dossier : réservées à `funding:share` (dirigeant, administrateur de cabinet)
et au module « funding », désactivé par défaut. Routes publiques : consultation en
lecture seule par le tiers destinataire, jeton dans le **corps** d'une requête POST
(jamais dans l'URL, qui finirait dans les journaux d'accès), débit limité.
"""

import uuid
from datetime import date, datetime
from typing import Annotated, Any
from urllib.parse import quote

from fastapi import APIRouter, Response, status
from pydantic import BaseModel, ConfigDict, Field

from kora.accounting import funding_share as service
from kora.api.v1.auth import RATE_LIMITED
from kora.api.v1.common import TENANT_ERRORS, WRITE_ERRORS, Limit, Offset, Page, RequestBody
from kora.auth.deps import Ctx, DbSession
from kora.core.errors import ErrorResponse
from kora.exports.service import MEDIA_TYPES
from kora.models.funding import FundingDocumentKind, FundingPackDocument
from kora.tenancy.deps import FundingShare
from kora.tenancy.module_config import require_enabled_module
from kora.tenancy.modules import Module

router = APIRouter(prefix="/companies/{company_id}/funding", tags=["financement"])
public_router = APIRouter(prefix="/funding-shares", tags=["financement"])

DocumentKind = FundingDocumentKind
Token = Annotated[str, Field(min_length=1, max_length=200)]

_FILE: dict[int | str, dict[str, Any]] = {
    200: {
        "content": {
            media: {"schema": {"type": "string", "format": "binary"}}
            for media in MEDIA_TYPES.values()
        },
        "description": "Document du dossier de financement",
    },
}
_PUBLIC_ERRORS: dict[int | str, dict[str, object]] = {
    400: {"model": ErrorResponse},
    409: {"model": ErrorResponse},
    429: {"model": ErrorResponse},
}


class _FromAttributes(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class FundingDocumentOut(_FromAttributes):
    kind: DocumentKind
    filename: str
    media_type: str
    size_bytes: int
    sha256: str


class FundingPackOut(_FromAttributes):
    id: uuid.UUID
    fiscal_year_id: uuid.UUID
    date_from: date
    date_to: date
    currency: str
    created_at: datetime
    documents: list[FundingDocumentOut]


class FundingPackCreate(RequestBody):
    fiscal_year_id: uuid.UUID
    # Arrêté intermédiaire facultatif ; à défaut, la fin de l'exercice.
    date_to: date | None = None


class FundingLinkCreate(RequestBody):
    recipient: Annotated[str, Field(min_length=1, max_length=200)]
    expires_in_days: Annotated[int, Field(ge=1, le=service.MAX_LINK_DAYS)] = (
        service.DEFAULT_LINK_DAYS
    )


class FundingLinkOut(_FromAttributes):
    id: uuid.UUID
    pack_id: uuid.UUID
    recipient: str
    expires_at: datetime
    revoked_at: datetime | None
    created_at: datetime


class FundingLinkCreatedOut(FundingLinkOut):
    # Affiché une seule fois : seule son empreinte est conservée.
    token: str


class FundingLinkSummaryOut(FundingLinkOut):
    access_count: int
    last_access_at: datetime | None


class FundingAccessOut(_FromAttributes):
    id: uuid.UUID
    document_kind: DocumentKind | None
    ip_address: str | None
    user_agent: str | None
    accessed_at: datetime


class FundingShareRequest(RequestBody):
    token: Token


class FundingShareDownloadRequest(RequestBody):
    token: Token
    kind: DocumentKind


class SharedFundingPackOut(BaseModel):
    company_name: str
    recipient: str
    date_from: date
    date_to: date
    currency: str
    generated_at: datetime
    expires_at: datetime
    documents: list[FundingDocumentOut]


def _pack_out(pack: Any, documents: list[FundingPackDocument]) -> FundingPackOut:
    return FundingPackOut(
        id=pack.id,
        fiscal_year_id=pack.fiscal_year_id,
        date_from=pack.date_from,
        date_to=pack.date_to,
        currency=pack.currency,
        created_at=pack.created_at,
        documents=[FundingDocumentOut.model_validate(d) for d in documents],
    )


def _file(document: FundingPackDocument, content: bytes) -> Response:
    return Response(
        content=content,
        media_type=document.media_type,
        headers={
            "Content-Disposition": (
                f'attachment; filename="{quote(document.filename)}"; '
                f"filename*=UTF-8''{quote(document.filename)}"
            ),
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


def _guard(tenant: FundingShare, db: DbSession) -> None:
    require_enabled_module(db, tenant.company_id, Module.FUNDING)


@router.post(
    "/packs",
    status_code=status.HTTP_201_CREATED,
    responses={**WRITE_ERRORS, 429: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
)
def create_pack(
    body: FundingPackCreate, tenant: FundingShare, db: DbSession, ctx: Ctx
) -> FundingPackOut:
    """Génère et fige les quatre documents (même instantané) ; quota d'exports KF-13."""
    _guard(tenant, db)
    pack, documents = service.create_pack(
        db,
        tenant.company_id,
        fiscal_year_id=body.fiscal_year_id,
        date_to=body.date_to,
        actor_user_id=tenant.user.id,
        ctx=ctx,
    )
    return _pack_out(pack, documents)


@router.get("/packs", responses=TENANT_ERRORS)
def list_packs(
    tenant: FundingShare, db: DbSession, limit: Limit = 20, offset: Offset = 0
) -> Page[FundingPackOut]:
    _guard(tenant, db)
    items, total = service.list_packs(db, tenant.company_id, limit=limit, offset=offset)
    return Page[FundingPackOut](
        items=[_pack_out(pack, docs) for pack, docs in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/packs/{pack_id}/documents/{kind}",
    response_class=Response,
    responses={**_FILE, **TENANT_ERRORS, 409: {"model": ErrorResponse}},
)
def read_document(
    pack_id: uuid.UUID, kind: DocumentKind, tenant: FundingShare, db: DbSession
) -> Response:
    _guard(tenant, db)
    document, content = service.read_document(db, tenant.company_id, pack_id, kind)
    return _file(document, content)


@router.post("/packs/{pack_id}/links", status_code=status.HTTP_201_CREATED, responses=WRITE_ERRORS)
def create_link(
    pack_id: uuid.UUID, body: FundingLinkCreate, tenant: FundingShare, db: DbSession, ctx: Ctx
) -> FundingLinkCreatedOut:
    _guard(tenant, db)
    created = service.create_link(
        db,
        tenant.company_id,
        pack_id,
        recipient=body.recipient,
        expires_in_days=body.expires_in_days,
        actor_user_id=tenant.user.id,
        ctx=ctx,
    )
    return FundingLinkCreatedOut(
        **FundingLinkOut.model_validate(created.link).model_dump(), token=created.token
    )


@router.get("/links", responses=TENANT_ERRORS)
def list_links(
    tenant: FundingShare, db: DbSession, limit: Limit = 20, offset: Offset = 0
) -> Page[FundingLinkSummaryOut]:
    _guard(tenant, db)
    items, total = service.list_links(db, tenant.company_id, limit=limit, offset=offset)
    return Page[FundingLinkSummaryOut](
        items=[
            FundingLinkSummaryOut(
                **FundingLinkOut.model_validate(item.link).model_dump(),
                access_count=item.access_count,
                last_access_at=item.last_access_at,
            )
            for item in items
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/links/{link_id}/revoke", responses=WRITE_ERRORS)
def revoke_link(
    link_id: uuid.UUID, tenant: FundingShare, db: DbSession, ctx: Ctx
) -> FundingLinkOut:
    _guard(tenant, db)
    link = service.revoke_link(
        db, tenant.company_id, link_id, actor_user_id=tenant.user.id, ctx=ctx
    )
    return FundingLinkOut.model_validate(link)


@router.get("/links/{link_id}/accesses", responses=TENANT_ERRORS)
def list_accesses(
    link_id: uuid.UUID, tenant: FundingShare, db: DbSession, limit: Limit = 50, offset: Offset = 0
) -> Page[FundingAccessOut]:
    _guard(tenant, db)
    items, total = service.list_accesses(db, tenant.company_id, link_id, limit=limit, offset=offset)
    return Page[FundingAccessOut](
        items=[FundingAccessOut.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@public_router.post("/consult", dependencies=RATE_LIMITED, responses=_PUBLIC_ERRORS)
def consult(body: FundingShareRequest, db: DbSession, ctx: Ctx) -> SharedFundingPackOut:
    """Consultation par le tiers : chaque ouverture est journalisée pour le dossier."""
    shared = service.consult(db, body.token, ctx)
    return SharedFundingPackOut(
        company_name=shared.company_name,
        recipient=shared.recipient,
        date_from=shared.pack.date_from,
        date_to=shared.pack.date_to,
        currency=shared.pack.currency,
        generated_at=shared.pack.created_at,
        expires_at=shared.expires_at,
        documents=[FundingDocumentOut.model_validate(d) for d in shared.documents],
    )


@public_router.post(
    "/download",
    dependencies=RATE_LIMITED,
    response_class=Response,
    responses={**_FILE, **_PUBLIC_ERRORS},
)
def download(body: FundingShareDownloadRequest, db: DbSession, ctx: Ctx) -> Response:
    document, content = service.download(db, body.token, body.kind, ctx)
    return _file(document, content)
