"""Contrôle d'intégrité des données d'un exercice (P2-08) : en lecture seule."""

import uuid
from datetime import datetime

from fastapi import APIRouter
from pydantic import BaseModel

from kora.accounting import integrity, reports
from kora.api.v1.common import TENANT_ERRORS
from kora.auth.deps import DbSession
from kora.db.snapshot import lecture_instantanee
from kora.models.common import utcnow
from kora.tenancy.deps import EntriesRead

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
