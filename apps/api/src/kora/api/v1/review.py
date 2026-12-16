"""Revue automatique du dossier (L5a) : points à vérifier, en lecture seule."""

import uuid
from datetime import date, datetime

from fastapi import APIRouter
from pydantic import BaseModel

from kora.accounting import reports, review
from kora.api.v1.common import TENANT_ERRORS
from kora.auth.deps import DbSession
from kora.db.snapshot import lecture_instantanee
from kora.models.common import utcnow
from kora.tenancy.deps import EntriesRead

router = APIRouter(prefix="/companies/{company_id}", tags=["revue automatique"])

_ERRORS = {**TENANT_ERRORS, 422: TENANT_ERRORS[404]}


class ReviewEntryOut(BaseModel):
    id: uuid.UUID
    entry_date: date
    journal_code: str
    number: int | None
    reference: str | None
    label: str
    # Montant en unités mineures, en chaîne de chiffres (type Money).
    amount: str
    status: str
    group: int | None


class ReviewAccountOut(BaseModel):
    id: uuid.UUID
    number: str
    label: str
    # Solde signé à la date de fin, en chaîne : positif = débiteur.
    balance: str


class ReviewFindingOut(BaseModel):
    rule: review.Rule
    severity: review.Severity
    # Nombre total de constats (écritures, groupes de doublons ou comptes) ; les listes
    # en citent au plus `limit`.
    count: int
    limit: int
    entries: list[ReviewEntryOut]
    accounts: list[ReviewAccountOut]


class ReviewSettingsOut(BaseModel):
    draft_age_days: int
    outlier_factor: int
    outlier_min_entries: int


class ReviewOut(BaseModel):
    fiscal_year_id: uuid.UUID
    date_from: date
    date_to: date
    generated_at: datetime
    settings: ReviewSettingsOut
    findings: list[ReviewFindingOut]


@router.get("/review", responses=_ERRORS)
def company_review(
    tenant: EntriesRead,
    db: DbSession,
    fiscal_year_id: uuid.UUID,
    date_from: date | None = None,
    date_to: date | None = None,
) -> ReviewOut:
    """Contrôles déterministes sur la période (exercice entier par défaut) : doublons
    probables, soldes anormaux, brouillons anciens, pièces manquantes, montants atypiques.
    Rien n'est modifié ; chaque constat est un point à vérifier par une personne."""
    period = reports.resolve_period(db, tenant.company_id, fiscal_year_id, date_from, date_to)
    with lecture_instantanee(tenant.company_id) as snap:
        findings = review.review(snap, tenant.company_id, period)
    return ReviewOut(
        fiscal_year_id=period.fiscal_year.id,
        date_from=period.date_from,
        date_to=period.date_to,
        generated_at=utcnow(),
        settings=ReviewSettingsOut(
            draft_age_days=review.DRAFT_AGE_DAYS,
            outlier_factor=review.OUTLIER_FACTOR,
            outlier_min_entries=review.OUTLIER_MIN_ENTRIES,
        ),
        findings=[
            ReviewFindingOut(
                rule=f.rule,
                severity=f.severity,
                count=f.count,
                limit=review.MAX_ITEMS,
                entries=[ReviewEntryOut(**{**vars(e), "amount": str(e.amount)}) for e in f.entries],
                accounts=[
                    ReviewAccountOut(
                        id=a.id, number=a.number, label=a.label, balance=str(a.balance)
                    )
                    for a in f.accounts
                ],
            )
            for f in findings
        ],
    )
