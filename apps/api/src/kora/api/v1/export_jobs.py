"""Exports comptables préparés en tâche de fond (lot L16a).

Mêmes documents, droits et quota que les exports synchrones (`exports.py`), qui
restent disponibles : la requête met la préparation en file et répond aussitôt ; le
fichier chiffré est téléchargeable par la personne qui l'a demandé pendant 24 h.
"""

import uuid
from datetime import date, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field

from kora.api.v1.common import TENANT_ERRORS, Limit, Offset, Page, RequestBody
from kora.api.v1.exports import file_response
from kora.auth.deps import Ctx, DbSession
from kora.core.errors import ErrorResponse, ServiceUnavailableError
from kora.exports import jobs
from kora.exports.service import MEDIA_TYPES
from kora.models.exports import ExportJob
from kora.tenancy.deps import EntriesRead
from kora.worker import tasks
from kora.worker.enqueue import enqueue

router = APIRouter(prefix="/companies/{company_id}/export-jobs", tags=["exports"])

_ERRORS: dict[int | str, dict[str, Any]] = {
    **TENANT_ERRORS,
    409: {"model": ErrorResponse},
    422: {"model": ErrorResponse},
    # KF-13 : quota d'exports dépassé (par utilisateur ou par dossier).
    429: {"model": ErrorResponse},
    503: {"model": ErrorResponse},
}

_FILE: dict[int | str, dict[str, Any]] = {
    200: {
        "content": {
            media: {"schema": {"type": "string", "format": "binary"}}
            for media in MEDIA_TYPES.values()
        },
        "description": "Fichier exporté",
    },
    **TENANT_ERRORS,
    503: {"model": ErrorResponse},
}


class ExportJobCreate(RequestBody):
    kind: jobs.JobKind
    file_format: Literal["pdf", "xlsx"]
    fiscal_year_id: uuid.UUID
    date_from: date | None = None
    date_to: date | None = None
    # Grand livre seulement : un compte ; tous si absent.
    account_id: uuid.UUID | None = None


class ExportJobOut(BaseModel):
    """État d'une préparation : paramètres, résultat (nom, taille, lignes) ou motif."""

    id: uuid.UUID
    kind: jobs.JobKind
    file_format: Literal["pdf", "xlsx"]
    fiscal_year_id: uuid.UUID
    date_from: date
    date_to: date
    account_id: uuid.UUID | None
    status: Literal["queued", "running", "succeeded", "failed", "expired"]
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    expires_at: datetime | None
    rows: int | None
    filename: str | None
    size_bytes: Annotated[int | None, Field(description="Taille du fichier en octets")]
    error_detail: str | None

    @classmethod
    def of(cls, job: ExportJob) -> "ExportJobOut":
        return cls(
            id=job.id,
            kind=job.kind,  # contrainte CHECK kind_valid
            file_format=job.file_format,  # contrainte CHECK format_valid
            fiscal_year_id=job.fiscal_year_id,
            date_from=job.date_from,
            date_to=job.date_to,
            account_id=job.account_id,
            status=job.status,  # contrainte CHECK status_valid
            created_at=job.created_at,
            started_at=job.started_at,
            finished_at=job.finished_at,
            expires_at=job.expires_at,
            rows=job.rows,
            filename=job.filename,
            size_bytes=job.size_bytes,
            error_detail=job.error_detail,
        )


@router.post("", status_code=202, responses=_ERRORS)
def create_export_job(
    tenant: EntriesRead, db: DbSession, ctx: Ctx, body: ExportJobCreate
) -> ExportJobOut:
    """Met en file la préparation d'un export (balance, grand livre, écritures, états, TFT)."""
    job = jobs.request_job(
        db,
        tenant.user,
        tenant.company_id,
        jobs.ExportRequest(
            kind=body.kind,
            file_format=body.file_format,
            fiscal_year_id=body.fiscal_year_id,
            date_from=body.date_from,
            date_to=body.date_to,
            account_id=body.account_id,
        ),
        ctx,
    )
    try:
        enqueue(tasks.run_export_job, str(tenant.company_id), str(job.id))
    except ServiceUnavailableError:
        jobs.abandon_job(tenant.company_id, job.id)
        raise
    return ExportJobOut.of(job)


@router.get("", responses=TENANT_ERRORS)
def list_export_jobs(
    tenant: EntriesRead, db: DbSession, limit: Limit = 20, offset: Offset = 0
) -> Page[ExportJobOut]:
    """Préparations demandées par la personne connectée, les plus récentes en tête."""
    items, total = jobs.list_jobs(db, tenant.user, tenant.company_id, limit=limit, offset=offset)
    return Page[ExportJobOut](
        items=[ExportJobOut.of(job) for job in items], total=total, limit=limit, offset=offset
    )


@router.get("/{job_id}", responses=TENANT_ERRORS)
def get_export_job(tenant: EntriesRead, db: DbSession, job_id: uuid.UUID) -> ExportJobOut:
    return ExportJobOut.of(jobs.get_job(db, tenant.user, tenant.company_id, job_id))


@router.get("/{job_id}/file", response_class=Response, responses=_FILE)
def download_export_job(
    tenant: EntriesRead, db: DbSession, ctx: Ctx, job_id: uuid.UUID
) -> Response:
    """Fichier préparé, tant qu'il n'a pas expiré ; chaque téléchargement est tracé."""
    return file_response(jobs.download(db, tenant.user, tenant.company_id, job_id, ctx))
