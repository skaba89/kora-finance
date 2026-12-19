"""Contrôle d'intégrité des données d'un exercice (P2-08) : en lecture seule."""

import uuid
from datetime import date, datetime

from fastapi import APIRouter
from pydantic import BaseModel

from kora.accounting import integrity, reports
from kora.api.v1.common import TENANT_ERRORS
from kora.auth.deps import DbSession
from kora.db.snapshot import lecture_instantanee
from kora.models.common import utcnow
from kora.models.integrity import IntegrityRun
from kora.tenancy.deps import EntriesPost, EntriesRead

router = APIRouter(prefix="/companies/{company_id}", tags=["intégrité des données"])

_ERRORS = {**TENANT_ERRORS, 422: TENANT_ERRORS[404]}


class IntegritySampleOut(BaseModel):
    id: uuid.UUID
    detail: str


class IntegrityCheckOut(BaseModel):
    check: integrity.Check
    ok: bool
    # Nombre total d'anomalies ; `samples` en cite au plus `limit`.
    count: int
    limit: int
    # Lignage : tables lues par le contrôle.
    sources: list[str]
    samples: list[IntegritySampleOut]


class IntegrityOut(BaseModel):
    fiscal_year_id: uuid.UUID
    generated_at: datetime
    ok: bool
    checks: list[IntegrityCheckOut]


@router.get("/integrity", responses=_ERRORS)
def company_integrity(
    tenant: EntriesRead, db: DbSession, fiscal_year_id: uuid.UUID
) -> IntegrityOut:
    """Revérifie sur les données stockées les invariants comptables de l'exercice
    (équilibre, montants des lignes, dates, numérotation, balance, lettrage). Rien n'est
    modifié ; une anomalie signale un défaut à analyser, jamais une correction à faire
    automatiquement."""
    period = reports.resolve_period(db, tenant.company_id, fiscal_year_id, None, None)
    with lecture_instantanee(tenant.company_id) as snap:
        results = integrity.check_integrity(snap, tenant.company_id, period.fiscal_year)
    checks = [
        IntegrityCheckOut(
            check=r.check,
            ok=r.ok,
            count=r.count,
            limit=integrity.MAX_SAMPLES,
            sources=list(r.sources),
            samples=[IntegritySampleOut(id=s.id, detail=s.detail) for s in r.samples],
        )
        for r in results
    ]
    return IntegrityOut(
        fiscal_year_id=period.fiscal_year.id,
        generated_at=utcnow(),
        ok=all(c.ok for c in checks),
        checks=checks,
    )


class IntegrityRunCheckOut(BaseModel):
    check: integrity.Check
    count: int
    samples: list[IntegritySampleOut]


class IntegrityRunOut(BaseModel):
    id: uuid.UUID
    fiscal_year_id: uuid.UUID
    origin: str
    run_date: date
    requested_by_user_id: uuid.UUID | None
    ok: bool
    anomaly_count: int
    created_at: datetime
    checks: list[IntegrityRunCheckOut]


def _run_out(run: IntegrityRun) -> IntegrityRunOut:
    return IntegrityRunOut(
        id=run.id,
        fiscal_year_id=run.fiscal_year_id,
        origin=run.origin,
        run_date=run.run_date,
        requested_by_user_id=run.requested_by_user_id,
        ok=run.ok,
        anomaly_count=run.anomaly_count,
        created_at=run.created_at,
        checks=[IntegrityRunCheckOut.model_validate(item) for item in run.results],
    )


@router.get("/integrity/runs", responses=_ERRORS)
def integrity_history(
    tenant: EntriesRead, db: DbSession, fiscal_year_id: uuid.UUID
) -> list[IntegrityRunOut]:
    """Derniers passages conservés du contrôle d'intégrité de l'exercice (manuels et
    planifiés), du plus récent au plus ancien."""
    period = reports.resolve_period(db, tenant.company_id, fiscal_year_id, None, None)
    runs = integrity.history(db, tenant.company_id, period.fiscal_year.id)
    return [_run_out(run) for run in runs]


@router.post("/integrity/runs", status_code=201, responses=_ERRORS)
def integrity_run_now(
    tenant: EntriesPost, db: DbSession, fiscal_year_id: uuid.UUID
) -> IntegrityRunOut:
    """Exécute le contrôle maintenant et conserve le résultat dans l'historique. Ne
    modifie aucune écriture. Réservé aux rôles qui valident les écritures."""
    period = reports.resolve_period(db, tenant.company_id, fiscal_year_id, None, None)
    with lecture_instantanee(tenant.company_id) as snap:
        results = integrity.check_integrity(snap, tenant.company_id, period.fiscal_year)
    run = integrity.record_run(
        db,
        tenant.company_id,
        period.fiscal_year,
        results,
        run_date=utcnow().date(),
        requested_by=tenant.user.id,
    )
    assert run is not None  # noqa: S101 (passage manuel : jamais écarté)
    db.commit()
    return _run_out(run)
