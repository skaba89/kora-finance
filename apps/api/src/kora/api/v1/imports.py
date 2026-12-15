"""Dépôt et précontrôle des imports comptables, sans création d'écriture."""

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from kora.accounting import import_jobs
from kora.accounting.entries import Actor
from kora.accounting.import_cancel import cancel_staged_import
from kora.accounting.import_confirm import confirm_staged_import
from kora.accounting.import_service import precheck_and_persist, read_precheck_report
from kora.accounting.import_storage import stage_import
from kora.accounting.import_validation import ImportReport
from kora.api.v1.common import Limit, Money, Offset, Page
from kora.auth.deps import Ctx, DbSession
from kora.auth.service import RequestContext
from kora.core.errors import ErrorResponse, PayloadTooLargeError, ServiceUnavailableError
from kora.models.imports import ImportJob
from kora.tenancy.deps import EntriesPost, EntriesWrite, TenantContext
from kora.worker import tasks
from kora.worker.enqueue import enqueue

router = APIRouter(prefix="/companies/{company_id}/accounting-imports", tags=["imports"])

# Sous le plafond de 12 MB du proxy, indépendamment des limites internes.
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_REPORT_ISSUES = 200


class ImportBatchOut(BaseModel):
    id: uuid.UUID
    expires_at: datetime


class ImportIssueOut(BaseModel):
    row: int
    code: str


class ImportReportOut(BaseModel):
    rows: int
    entries: int
    debit: Money
    credit: Money
    valid: bool
    issue_count: int
    issues: list[ImportIssueOut]

    @classmethod
    def of(cls, report: ImportReport) -> "ImportReportOut":
        return cls(
            rows=report.rows,
            entries=report.entries,
            debit=report.debit,
            credit=report.credit,
            valid=report.valid,
            issue_count=len(report.issues),
            issues=[
                ImportIssueOut(row=issue.row, code=issue.code)
                for issue in report.issues[:MAX_REPORT_ISSUES]
            ],
        )


class ImportPrecheckPage(BaseModel):
    """Rapport persisté : synthèse complète et page d'anomalies relue depuis la base."""

    precheck_at: datetime
    rows: int
    entries: int
    debit: Money
    credit: Money
    valid: bool
    issue_count: int
    stored_issues: int
    offset: int
    has_more: bool
    issues: list[ImportIssueOut]


class ImportConfirmationOut(BaseModel):
    """Résultat d'une confirmation : des comptes, jamais le contenu du fichier."""

    confirmed_at: datetime
    entries: int
    lines: int
    debit: Money
    credit: Money


class ImportCancellationOut(BaseModel):
    """Résultat d'une annulation : des comptes, jamais le contenu du fichier."""

    cancelled_at: datetime
    entries_removed: int
    lines_removed: int


class ImportJobRequest(BaseModel):
    kind: Literal["precheck", "confirm"]


class ImportJobOut(BaseModel):
    """État d'une tâche de fond : des comptes ou un motif, jamais le contenu du fichier."""

    id: uuid.UUID
    batch_id: uuid.UUID
    kind: Literal["precheck", "confirm", "post"]
    status: Literal["queued", "running", "succeeded", "failed"]
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    # Comptes du résultat ; montants en chaînes de chiffres (type Money).
    result: dict[str, int | bool | str] | None
    error_detail: str | None
    error_samples: list[str]

    @classmethod
    def of(cls, job: ImportJob) -> "ImportJobOut":
        result: dict[str, int | bool | str] | None = None
        if job.result is not None:
            result = {
                key: (str(value) if key in ("debit", "credit") else value)
                for key, value in job.result.items()
            }
        return cls(
            id=job.id,
            batch_id=job.batch_id,
            kind=job.kind,
            status=job.status,
            created_at=job.created_at,
            started_at=job.started_at,
            finished_at=job.finished_at,
            result=result,
            error_detail=job.error_detail,
            error_samples=job.error_samples or [],
        )


def _start_job(
    tenant: TenantContext, batch_id: uuid.UUID, kind: import_jobs.JobKind, ctx: RequestContext
) -> ImportJobOut:
    job = import_jobs.request_job(tenant.user, tenant.company_id, batch_id, kind, ctx)
    try:
        enqueue(tasks.run_import_job, str(tenant.company_id), str(job.id))
    except ServiceUnavailableError:
        import_jobs.abandon_job(tenant.company_id, job.id)
        raise
    return ImportJobOut.of(job)


async def _read_body(request: Request) -> bytes:
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > MAX_UPLOAD_BYTES:
        raise PayloadTooLargeError("Le fichier dépasse 10 Mio.")
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > MAX_UPLOAD_BYTES:
            raise PayloadTooLargeError("Le fichier dépasse 10 Mio.")
        content.extend(chunk)
    return bytes(content)


_ERRORS: dict[int | str, dict[str, Any]] = {
    code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422, 429, 503)
}


@router.post(
    "",
    responses={**_ERRORS, 413: {"model": ErrorResponse}},
    openapi_extra={
        "requestBody": {
            "required": True,
            "description": "Fichier brut CSV, FEC ou XLSX (10 Mio maximum)",
            "content": {
                "application/octet-stream": {"schema": {"type": "string", "format": "binary"}}
            },
        }
    },
)
async def upload_accounting_import(
    tenant: EntriesWrite,
    request: Request,
    file_format: Literal["csv", "fec", "xlsx"],
    source_currency: Annotated[str, Query(min_length=3, max_length=3)],
    fec_delimiter: Literal["\t", "|"] = "|",
) -> ImportBatchOut:
    content = await _read_body(request)
    result = await run_in_threadpool(
        stage_import,
        tenant.user,
        tenant.company_id,
        content,
        file_format=file_format,
        source_currency=source_currency,
        fec_delimiter=fec_delimiter,
    )
    return ImportBatchOut(id=result.id, expires_at=result.expires_at)


@router.post("/{batch_id}/precheck", responses=_ERRORS)
def precheck_accounting_import(tenant: EntriesWrite, batch_id: uuid.UUID) -> ImportReportOut:
    """Précontrôle le fichier déposé et conserve le rapport jusqu'à l'expiration."""
    return ImportReportOut.of(precheck_and_persist(tenant.user, tenant.company_id, batch_id))


@router.get("/{batch_id}/precheck", responses=_ERRORS)
def read_accounting_import_precheck(
    tenant: EntriesWrite,
    batch_id: uuid.UUID,
    limit: Annotated[int, Query(ge=1, le=MAX_REPORT_ISSUES)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ImportPrecheckPage:
    """Relit le rapport conservé, anomalies par pages ordonnées (aucun rechargement)."""
    report = read_precheck_report(
        tenant.user, tenant.company_id, batch_id, limit=limit, offset=offset
    )
    next_offset = offset + len(report.issues)
    return ImportPrecheckPage(
        precheck_at=report.precheck_at,
        rows=report.rows,
        entries=report.entries,
        debit=report.debit,
        credit=report.credit,
        valid=report.valid,
        issue_count=report.issue_count,
        stored_issues=report.stored_issues,
        offset=offset,
        has_more=next_offset < report.stored_issues,
        issues=[ImportIssueOut(row=issue.row, code=issue.code) for issue in report.issues],
    )


@router.post("/{batch_id}/confirm", responses=_ERRORS)
def confirm_accounting_import(
    tenant: EntriesWrite, batch_id: uuid.UUID, ctx: Ctx
) -> ImportConfirmationOut:
    """Confirme l'import à la demande explicite de l'utilisateur : les écritures sont
    créées en brouillons dans une transaction unique, jamais validées ni numérotées
    automatiquement. Un second appel est refusé (aucune duplication)."""
    confirmation = confirm_staged_import(
        tenant.user,
        tenant.company_id,
        batch_id,
        actor=Actor(tenant.company_id, tenant.user.id, ctx),
    )
    return ImportConfirmationOut(
        confirmed_at=confirmation.confirmed_at,
        entries=confirmation.entries,
        lines=confirmation.lines,
        debit=confirmation.debit,
        credit=confirmation.credit,
    )


@router.post("/{batch_id}/cancel", responses=_ERRORS)
def cancel_accounting_import(
    tenant: EntriesWrite, batch_id: uuid.UUID, ctx: Ctx
) -> ImportCancellationOut:
    """Annule définitivement un batch non validé : un dépôt simple disparaît, un
    batch confirmé voit ses brouillons encore présents supprimés. Toute écriture
    déjà validée interdit l'annulation (409) : corrigez-la par contre-passation.
    Le même fichier peut ensuite être redéposé sur un batch neuf."""
    cancellation = cancel_staged_import(
        tenant.user,
        tenant.company_id,
        batch_id,
        actor=Actor(tenant.company_id, tenant.user.id, ctx),
    )
    return ImportCancellationOut(
        cancelled_at=cancellation.cancelled_at,
        entries_removed=cancellation.entries_removed,
        lines_removed=cancellation.lines_removed,
    )


@router.post("/{batch_id}/jobs", status_code=202, responses=_ERRORS)
def start_accounting_import_job(
    tenant: EntriesWrite, batch_id: uuid.UUID, body: ImportJobRequest, ctx: Ctx
) -> ImportJobOut:
    """Lance le précontrôle ou la confirmation en tâche de fond (gros fichiers) : mêmes
    contrôles que les routes synchrones, une seule tâche active par import (409)."""
    return _start_job(tenant, batch_id, import_jobs.JobKind(body.kind), ctx)


@router.post("/{batch_id}/post-job", status_code=202, responses=_ERRORS)
def start_accounting_import_post_job(
    tenant: EntriesPost, batch_id: uuid.UUID, ctx: Ctx
) -> ImportJobOut:
    """Validation en masse des brouillons d'un import confirmé, en tâche de fond : tout
    ou rien, ordre chronologique, réservée aux rôles autorisés à valider."""
    return _start_job(tenant, batch_id, import_jobs.JobKind.POST, ctx)


@router.get("/{batch_id}/jobs", responses=_ERRORS)
def list_accounting_import_jobs(
    tenant: EntriesWrite,
    batch_id: uuid.UUID,
    db: DbSession,
    limit: Limit = 20,
    offset: Offset = 0,
) -> Page[ImportJobOut]:
    items, total = import_jobs.list_jobs(
        db, tenant.company_id, batch_id, limit=limit, offset=offset
    )
    return Page[ImportJobOut](
        items=[ImportJobOut.of(job) for job in items], total=total, limit=limit, offset=offset
    )


@router.get("/{batch_id}/jobs/{job_id}", responses=_ERRORS)
def read_accounting_import_job(
    tenant: EntriesWrite, batch_id: uuid.UUID, job_id: uuid.UUID, db: DbSession
) -> ImportJobOut:
    return ImportJobOut.of(import_jobs.get_job(db, tenant.company_id, batch_id, job_id))
