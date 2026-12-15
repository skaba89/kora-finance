"""Tâches de fond des imports (lot L2) : la requête HTTP ne fait que mettre en file.

Les gros fichiers (jusqu'à 100 000 lignes) ne tiennent pas dans le délai d'une requête :
le précontrôle, la confirmation et la validation en masse sont exécutés par le worker,
avec les **mêmes services** que les routes synchrones (droits revérifiés à l'exécution,
quotas, verrous, tout ou rien). L'utilisateur suit l'état de la tâche.

- une seule tâche active (en file ou en cours) par import, imposée par la base ;
- une tâche bloquée au-delà de `STALE_AFTER` (worker arrêté, message perdu) est
  déclarée échouée à la demande suivante, sans jamais bloquer l'import ;
- le résultat ne contient que des comptes ; un échec métier conserve son motif et
  au plus 10 exemples, une erreur inattendue un message générique (détail au journal).
"""

import logging
import uuid
from datetime import timedelta
from enum import StrEnum
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from kora.accounting.entries import Actor
from kora.accounting.import_confirm import confirm_staged_import
from kora.accounting.import_post import post_staged_import
from kora.accounting.import_service import precheck_and_persist
from kora.auth.service import RequestContext
from kora.core.errors import (
    BusinessRuleError,
    ConflictError,
    ForbiddenError,
    KoraError,
    NotFoundError,
    ServiceUnavailableError,
)
from kora.db.session import get_sessionmaker
from kora.db.tenant import bind_tenant
from kora.models.common import utcnow
from kora.models.identity import User
from kora.models.imports import ImportBatch, ImportJob
from kora.tenancy.access import resolve_role
from kora.tenancy.archive import bind_active_dossier
from kora.tenancy.permissions import Permission, permissions_for

logger = logging.getLogger(__name__)

# Au-delà, une tâche « en file » ou « en cours » est réputée perdue. Supérieur à la
# limite de durée du worker (`JOB_TIME_LIMIT_MS`).
STALE_AFTER = timedelta(minutes=30)
JOB_TIME_LIMIT_MS = 20 * 60 * 1000
MAX_SAMPLES = 10
ACTIVE = ("queued", "running")
INTERNAL_ERROR = (
    "La tâche n'a pas abouti à la suite d'une erreur interne. "
    "Réessayez ; si le problème persiste, contactez le support."
)
LOST = "La tâche a été interrompue avant la fin (redémarrage du service). Relancez-la."


class JobKind(StrEnum):
    PRECHECK = "precheck"
    CONFIRM = "confirm"
    POST = "post"


_REQUIRED = {
    JobKind.PRECHECK: Permission.ENTRIES_WRITE,
    JobKind.CONFIRM: Permission.ENTRIES_WRITE,
    JobKind.POST: Permission.ENTRIES_POST,
}


def _authorize(session: Session, user: User, company_id: uuid.UUID, kind: JobKind) -> None:
    bind_tenant(session, company_id)
    role = resolve_role(session, user, company_id)
    if role is None:
        raise NotFoundError("Dossier introuvable.")
    if _REQUIRED[kind] not in permissions_for(role):
        raise ForbiddenError("Votre rôle ne permet pas cette action.")


def _fail(job: ImportJob, detail: str, samples: list[str] | None = None) -> None:
    job.status = "failed"
    job.finished_at = utcnow()
    job.result = None
    job.error_detail = detail[:500]
    job.error_samples = [s[:300] for s in samples[:MAX_SAMPLES]] if samples else None


def request_job(
    user: User,
    company_id: uuid.UUID,
    batch_id: uuid.UUID,
    kind: JobKind,
    ctx: RequestContext,
) -> ImportJob:
    """Crée la tâche (état « en file ») ; la mise en file du worker suit le commit."""
    with get_sessionmaker()() as session, session.begin():
        _authorize(session, user, company_id, kind)
        batch = session.scalar(
            select(ImportBatch)
            .where(ImportBatch.tenant_id == company_id, ImportBatch.id == batch_id)
            .with_for_update()
        )
        if batch is None or batch.expires_at <= utcnow():
            raise NotFoundError("Import introuvable ou expiré.")
        if kind is JobKind.CONFIRM and batch.confirmed_at is not None:
            raise ConflictError("Cet import a déjà été confirmé.")
        if kind is JobKind.POST and batch.confirmed_at is None:
            raise BusinessRuleError("Confirmez l'import avant de valider ses écritures.")
        active = session.scalar(
            select(ImportJob)
            .where(
                ImportJob.tenant_id == company_id,
                ImportJob.batch_id == batch_id,
                ImportJob.status.in_(ACTIVE),
            )
            .with_for_update()
        )
        if active is not None:
            since = active.started_at or active.created_at
            if utcnow() - since < STALE_AFTER:
                raise ConflictError("Une tâche est déjà en cours pour cet import.")
            _fail(active, LOST)
            session.flush()
        job = ImportJob(
            tenant_id=company_id,
            batch_id=batch_id,
            kind=kind.value,
            status="queued",
            requested_by_user_id=user.id,
            ip_address=ctx.ip_address,
        )
        session.add(job)
        session.flush()
        return job


def abandon_job(company_id: uuid.UUID, job_id: uuid.UUID) -> None:
    """La file d'attente est injoignable : la tâche ne restera pas « en file »."""
    with get_sessionmaker()() as session, session.begin():
        bind_tenant(session, company_id)
        job = session.scalar(
            select(ImportJob)
            .where(ImportJob.tenant_id == company_id, ImportJob.id == job_id)
            .with_for_update()
        )
        if job is not None and job.status == "queued":
            _fail(job, "Le service de traitement est indisponible. Réessayez plus tard.")


def _start(company_id: uuid.UUID, job_id: uuid.UUID) -> tuple[ImportJob, User] | None:
    with get_sessionmaker()() as session, session.begin():
        if not bind_active_dossier(session, company_id):
            job = session.scalar(
                select(ImportJob)
                .where(ImportJob.tenant_id == company_id, ImportJob.id == job_id)
                .with_for_update()
            )
            if job is not None and job.status in ACTIVE:
                _fail(job, "Le dossier a été archivé : la tâche n'a pas été exécutée.")
            return None
        job = session.scalar(
            select(ImportJob)
            .where(ImportJob.tenant_id == company_id, ImportJob.id == job_id)
            .with_for_update()
        )
        # Message rejoué ou tâche déjà déclarée perdue : rien à faire.
        if job is None or job.status != "queued":
            return None
        user = session.get(User, job.requested_by_user_id)
        if user is None or not user.is_active:
            _fail(job, "Le compte qui a demandé la tâche n'est plus actif.")
            return None
        job.status = "running"
        job.started_at = utcnow()
        return job, user


def _execute(kind: JobKind, user: User, company_id: uuid.UUID, job: ImportJob) -> dict[str, Any]:
    actor = Actor(company_id, user.id, RequestContext(ip_address=job.ip_address))
    if kind is JobKind.PRECHECK:
        report = precheck_and_persist(user, company_id, job.batch_id)
        return {
            "rows": report.rows,
            "entries": report.entries,
            "debit": report.debit,
            "credit": report.credit,
            "valid": report.valid,
            "issue_count": len(report.issues),
        }
    if kind is JobKind.CONFIRM:
        confirmation = confirm_staged_import(user, company_id, job.batch_id, actor=actor)
        return {
            "entries": confirmation.entries,
            "lines": confirmation.lines,
            "debit": confirmation.debit,
            "credit": confirmation.credit,
        }
    posting = post_staged_import(user, company_id, job.batch_id, actor=actor)
    return {"entries": posting.entries}


def _finish(
    company_id: uuid.UUID,
    job_id: uuid.UUID,
    *,
    result: dict[str, Any] | None = None,
    error: tuple[str, list[str]] | None = None,
) -> None:
    with get_sessionmaker()() as session, session.begin():
        bind_tenant(session, company_id)
        job = session.scalar(
            select(ImportJob)
            .where(ImportJob.tenant_id == company_id, ImportJob.id == job_id)
            .with_for_update()
        )
        # Batch purgé ou annulé pendant l'exécution (CASCADE), ou tâche déclarée perdue.
        if job is None or job.status != "running":
            return
        if error is not None:
            _fail(job, *error)
        else:
            job.status = "succeeded"
            job.finished_at = utcnow()
            job.result = result


def run_job(company_id: uuid.UUID, job_id: uuid.UUID) -> None:
    """Point d'entrée du worker : exécute une fois, consigne le résultat ou l'échec."""
    started = _start(company_id, job_id)
    if started is None:
        return
    job, user = started
    try:
        result = _execute(JobKind(job.kind), user, company_id, job)
    except ServiceUnavailableError as exc:
        _finish(company_id, job_id, error=(exc.detail, []))
    except KoraError as exc:
        _finish(company_id, job_id, error=(exc.detail, [str(e) for e in exc.errors]))
    except Exception:
        logger.exception("tâche d'import en échec", extra={"tache": str(job_id)})
        _finish(company_id, job_id, error=(INTERNAL_ERROR, []))
    else:
        _finish(company_id, job_id, result=result)


def get_job(
    session: Session, company_id: uuid.UUID, batch_id: uuid.UUID, job_id: uuid.UUID
) -> ImportJob:
    job = session.scalar(
        select(ImportJob).where(
            ImportJob.tenant_id == company_id,
            ImportJob.batch_id == batch_id,
            ImportJob.id == job_id,
        )
    )
    if job is None:
        raise NotFoundError("Tâche introuvable.")
    return job


def list_jobs(
    session: Session, company_id: uuid.UUID, batch_id: uuid.UUID, *, limit: int, offset: int
) -> tuple[list[ImportJob], int]:
    where = (ImportJob.tenant_id == company_id, ImportJob.batch_id == batch_id)
    total = session.scalar(select(func.count()).select_from(ImportJob).where(*where)) or 0
    items = list(
        session.scalars(
            select(ImportJob)
            .where(*where)
            .order_by(ImportJob.created_at.desc(), ImportJob.id)
            .limit(limit)
            .offset(offset)
        )
    )
    return items, total
