"""Exports préparés en tâche de fond (lot L16a), sur le modèle des tâches d'import (L2).

La requête HTTP vérifie les droits, la période et le quota d'exports (KF-13), crée la
tâche puis la met en file. Le worker relit les droits, produit le fichier avec le
**même code** que l'export synchrone (`service.render_core`, instantané KF-05), le
chiffre (`storage.objects.seal`) et le dépose sous `exports/<dossier>/<tâche>`.

- une tâche n'est visible et téléchargeable que par la personne qui l'a demandée ;
- au plus `MAX_ACTIVE_PER_USER` tâches en file ou en cours par personne et par dossier ;
- une tâche bloquée au-delà de `STALE_AFTER` est déclarée perdue à la demande suivante ;
- le fichier est conservé `RETENTION` puis purgé par le worker (état « expired ») ;
- génération et téléchargement sont tracés dans le journal d'audit.
"""

import logging
import uuid
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal, cast, get_args

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from kora.accounting.reports import resolve_period
from kora.audit.service import record_event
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
from kora.exports import service
from kora.exports.service import MEDIA_TYPES, ExportFile, Format
from kora.models.common import utcnow
from kora.models.exports import ExportJob
from kora.models.identity import Company, User
from kora.storage import objects
from kora.tenancy.access import resolve_role
from kora.tenancy.archive import bind_active_dossier
from kora.tenancy.permissions import Permission, permissions_for

logger = logging.getLogger(__name__)

JobKind = Literal["balance", "grand-livre", "ecritures", "etats-financiers", "tft"]
JOB_KINDS: tuple[str, ...] = get_args(JobKind)

# Au-delà, une tâche « en file » ou « en cours » est réputée perdue. Supérieur à la
# limite de durée du worker (`JOB_TIME_LIMIT_MS`).
STALE_AFTER = timedelta(minutes=30)
JOB_TIME_LIMIT_MS = 15 * 60 * 1000
RETENTION = timedelta(hours=24)
MAX_ACTIVE_PER_USER = 3
ACTIVE = ("queued", "running")
INTERNAL_ERROR = (
    "L'export n'a pas abouti à la suite d'une erreur interne. "
    "Réessayez ; si le problème persiste, contactez le support."
)
LOST = "La préparation a été interrompue avant la fin (redémarrage du service). Relancez-la."


@dataclass(frozen=True)
class ExportRequest:
    kind: JobKind
    file_format: Format
    fiscal_year_id: uuid.UUID
    date_from: date | None
    date_to: date | None
    account_id: uuid.UUID | None


def storage_key(company_id: uuid.UUID, job_id: uuid.UUID) -> str:
    return f"exports/{company_id}/{job_id}"


def _authorize(session: Session, user: User, company_id: uuid.UUID) -> None:
    role = resolve_role(session, user, company_id)
    if role is None:
        raise NotFoundError("Dossier introuvable.")
    if not user.is_active or Permission.ENTRIES_READ not in permissions_for(role):
        raise ForbiddenError("Votre rôle ne permet pas cette action.")


def _fail(job: ExportJob, detail: str) -> None:
    job.status = "failed"
    job.finished_at = utcnow()
    job.error_detail = detail[:500]


def request_job(
    session: Session, user: User, company_id: uuid.UUID, request: ExportRequest, ctx: RequestContext
) -> ExportJob:
    """Crée la tâche (état « en file ») et la valide ; la mise en file suit le commit.

    Le quota d'exports est consommé à la demande, comme pour un export synchrone :
    préparer en tâche de fond ne contourne pas le budget KF-13."""
    if request.kind not in JOB_KINDS:
        raise NotFoundError("Type d'export inconnu.")
    if request.account_id is not None and request.kind != "grand-livre":
        raise BusinessRuleError("Le compte ne s'applique qu'au grand livre.")
    bind_tenant(session, company_id)
    _authorize(session, user, company_id)
    period = resolve_period(
        session, company_id, request.fiscal_year_id, request.date_from, request.date_to
    )
    active = list(
        session.scalars(
            select(ExportJob)
            .where(
                ExportJob.tenant_id == company_id,
                ExportJob.requested_by_user_id == user.id,
                ExportJob.status.in_(ACTIVE),
            )
            .with_for_update()
        )
    )
    now = utcnow()
    live = 0
    for job in active:
        if now - (job.started_at or job.created_at) >= STALE_AFTER:
            _fail(job, LOST)
        else:
            live += 1
    if live >= MAX_ACTIVE_PER_USER:
        raise ConflictError(
            f"{MAX_ACTIVE_PER_USER} exports sont déjà en préparation. "
            "Attendez la fin de l'un d'eux."
        )
    service.check_quota(user.id, company_id)
    job = ExportJob(
        tenant_id=company_id,
        kind=request.kind,
        file_format=request.file_format,
        fiscal_year_id=period.fiscal_year.id,
        date_from=period.date_from,
        date_to=period.date_to,
        account_id=request.account_id,
        status="queued",
        requested_by_user_id=user.id,
        ip_address=ctx.ip_address,
    )
    session.add(job)
    session.commit()
    return job


def abandon_job(company_id: uuid.UUID, job_id: uuid.UUID) -> None:
    """La file d'attente est injoignable : la tâche ne restera pas « en file »."""
    with get_sessionmaker()() as session, session.begin():
        bind_tenant(session, company_id)
        job = session.scalar(
            select(ExportJob)
            .where(ExportJob.tenant_id == company_id, ExportJob.id == job_id)
            .with_for_update()
        )
        if job is not None and job.status == "queued":
            _fail(job, "Le service de préparation est indisponible. Réessayez plus tard.")


def _start(company_id: uuid.UUID, job_id: uuid.UUID) -> uuid.UUID | None:
    """Passe la tâche « en cours » ; renvoie l'identifiant du demandeur, ou None."""
    with get_sessionmaker()() as session, session.begin():
        archived = not bind_active_dossier(session, company_id)
        job = session.scalar(
            select(ExportJob)
            .where(ExportJob.tenant_id == company_id, ExportJob.id == job_id)
            .with_for_update()
        )
        # Message rejoué ou tâche déjà déclarée perdue : rien à faire.
        if job is None or job.status != "queued":
            return None
        if archived:
            _fail(job, "Le dossier a été archivé : l'export n'a pas été préparé.")
            return None
        user = session.get(User, job.requested_by_user_id)
        try:
            if user is None:
                raise ForbiddenError("Votre rôle ne permet pas cette action.")
            _authorize(session, user, company_id)
        except KoraError:
            _fail(job, "Le compte qui a demandé l'export n'a plus accès à ce dossier.")
            return None
        job.status = "running"
        job.started_at = utcnow()
        return job.requested_by_user_id


def _produce(company_id: uuid.UUID, job_id: uuid.UUID) -> tuple[ExportFile, int]:
    with get_sessionmaker()() as session:
        bind_tenant(session, company_id)
        job = session.scalar(
            select(ExportJob).where(ExportJob.tenant_id == company_id, ExportJob.id == job_id)
        )
        company = session.get(Company, company_id)
        if job is None or company is None:
            raise NotFoundError("Export introuvable.")
        period = resolve_period(session, company_id, job.fiscal_year_id, job.date_from, job.date_to)
        # Valeurs garanties par les contraintes CHECK kind_valid et format_valid.
        return service.render_core(
            company,
            period,
            kind=cast(JobKind, job.kind),
            file_format=cast(Format, job.file_format),
            account_id=job.account_id,
        )


def _finish(
    company_id: uuid.UUID,
    job_id: uuid.UUID,
    *,
    produced: tuple[ExportFile, int, objects.SealedObject] | None = None,
    error: str | None = None,
) -> bool:
    """Consigne le résultat ; renvoie False si la tâche n'était plus « en cours »."""
    with get_sessionmaker()() as session, session.begin():
        bind_tenant(session, company_id)
        job = session.scalar(
            select(ExportJob)
            .where(ExportJob.tenant_id == company_id, ExportJob.id == job_id)
            .with_for_update()
        )
        if job is None or job.status != "running":
            return False
        if produced is None:
            _fail(job, error or INTERNAL_ERROR)
            return True
        exported, rows, sealed = produced
        job.status = "succeeded"
        job.finished_at = utcnow()
        job.expires_at = job.finished_at + RETENTION
        job.rows = rows
        job.filename = exported.filename
        job.size_bytes = len(exported.content)
        job.storage_key = storage_key(company_id, job_id)
        job.wrapped_key = sealed.wrapped_key
        record_event(
            session,
            action="export.generated",
            entity_type="export",
            entity_id=job.id,
            payload={
                "type": job.kind,
                "format": job.file_format,
                "du": job.date_from.isoformat(),
                "au": job.date_to.isoformat(),
                "compte": str(job.account_id) if job.account_id else None,
                "lignes": rows,
                "mode": "tache_de_fond",
            },
            actor_user_id=job.requested_by_user_id,
            ip_address=job.ip_address,
        )
        return True


def run_job(company_id: uuid.UUID, job_id: uuid.UUID) -> None:
    """Point d'entrée du worker : exécute une fois, consigne le fichier ou l'échec."""
    if _start(company_id, job_id) is None:
        return
    key = storage_key(company_id, job_id)
    try:
        exported, rows = _produce(company_id, job_id)
        sealed = objects.seal(exported.content, key)
        objects.put(key, sealed)
    except ServiceUnavailableError as exc:
        _finish(company_id, job_id, error=exc.detail)
        return
    except KoraError as exc:
        _finish(company_id, job_id, error=exc.detail)
        return
    except Exception:
        logger.exception("export en tâche de fond en échec", extra={"tache": str(job_id)})
        _finish(company_id, job_id, error=INTERNAL_ERROR)
        return
    if not _finish(company_id, job_id, produced=(exported, rows, sealed)):
        # Tâche déclarée perdue entre-temps : l'objet déposé ne doit pas rester. Une
        # suppression en échec remonte au worker (journalisée par Dramatiq).
        objects.delete(key)


def _own_job(session: Session, user: User, company_id: uuid.UUID, job_id: uuid.UUID) -> ExportJob:
    job = session.scalar(
        select(ExportJob).where(
            ExportJob.tenant_id == company_id,
            ExportJob.id == job_id,
            ExportJob.requested_by_user_id == user.id,
        )
    )
    if job is None:
        raise NotFoundError("Export introuvable.")
    return job


def get_job(session: Session, user: User, company_id: uuid.UUID, job_id: uuid.UUID) -> ExportJob:
    return _own_job(session, user, company_id, job_id)


def list_jobs(
    session: Session, user: User, company_id: uuid.UUID, *, limit: int, offset: int
) -> tuple[list[ExportJob], int]:
    where = (ExportJob.tenant_id == company_id, ExportJob.requested_by_user_id == user.id)
    total = session.scalar(select(func.count()).select_from(ExportJob).where(*where)) or 0
    items = list(
        session.scalars(
            select(ExportJob)
            .where(*where)
            .order_by(ExportJob.created_at.desc(), ExportJob.id)
            .limit(limit)
            .offset(offset)
        )
    )
    return items, total


def download(
    session: Session, user: User, company_id: uuid.UUID, job_id: uuid.UUID, ctx: RequestContext
) -> ExportFile:
    """Fichier déchiffré de la tâche ; chaque téléchargement est tracé."""
    job = _own_job(session, user, company_id, job_id)
    key, wrapped, filename = job.storage_key, job.wrapped_key, job.filename
    if (
        job.status != "succeeded"
        or job.expires_at is None
        or job.expires_at <= utcnow()
        or key is None
        or wrapped is None
        or filename is None
    ):
        raise NotFoundError("Fichier indisponible : export non terminé ou expiré.")
    try:
        # Nonce (12 octets) et étiquette GCM (16 octets) en plus du contenu.
        blob = objects.get(key, max_bytes=(job.size_bytes or 0) + 64)
        content = objects.unseal(blob, wrapped, key)
    except objects.CorruptedObjectError as exc:
        logger.error("export illisible", extra={"tache": str(job.id)})
        raise ServiceUnavailableError("Le fichier de l'export est illisible. Relancez-le.") from exc
    record_event(
        session,
        action="export.downloaded",
        entity_type="export",
        entity_id=job.id,
        payload={"type": job.kind, "format": job.file_format},
        actor_user_id=user.id,
        ip_address=ctx.ip_address,
    )
    session.commit()
    return ExportFile(content, filename, MEDIA_TYPES[job.file_format])


def purge_expired(company_id: uuid.UUID, *, limit: int = 100) -> int:
    """Supprime les fichiers expirés (objet S3 d'abord, puis état « expired »).

    Réservé au worker. Une suppression S3 en échec laisse la tâche intacte : elle sera
    reprise au prochain balayage."""
    cutoff = utcnow()
    with get_sessionmaker()() as session:
        bind_tenant(session, company_id)
        ids = list(
            session.scalars(
                select(ExportJob.id)
                .where(
                    ExportJob.tenant_id == company_id,
                    ExportJob.status == "succeeded",
                    ExportJob.expires_at <= cutoff,
                )
                .order_by(ExportJob.expires_at, ExportJob.id)
                .limit(limit)
            )
        )
    removed = 0
    for job_id in ids:
        with get_sessionmaker()() as session, session.begin():
            bind_tenant(session, company_id)
            job = session.scalar(
                select(ExportJob)
                .where(
                    ExportJob.tenant_id == company_id,
                    ExportJob.id == job_id,
                    ExportJob.status == "succeeded",
                )
                .with_for_update()
            )
            if job is None or job.storage_key is None:
                continue
            objects.delete(job.storage_key)
            job.status = "expired"
            job.storage_key = None
            job.wrapped_key = None
        removed += 1
    return removed
