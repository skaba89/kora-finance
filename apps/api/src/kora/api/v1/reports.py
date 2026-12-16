"""États comptables : balance générale et grand livre (écritures validées)."""

import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from kora.accounting import reports
from kora.accounting.budget_actuals import read_budget_actuals
from kora.accounting.budget_creation import create_budget
from kora.accounting.budget_dimension import (
    BudgetDimensionKind,
    create_dimension,
    list_dimensions,
)
from kora.accounting.budget_pacing import (
    exercise_months,
    pace,
    read_monthly_actuals,
)
from kora.accounting.budget_phasing import (
    current_phasings,
    monthly_budgets,
    phased_prorata,
    set_phasing,
)
from kora.accounting.budget_revision import revise_budget
from kora.accounting.reports import AccountFilter, BalanceRow
from kora.api.v1.common import (
    TENANT_ERRORS,
    WRITE_ERRORS,
    Limit,
    Money,
    Offset,
    RequestBody,
    SignedMoney,
)
from kora.auth.deps import DbSession
from kora.db.snapshot import lecture_instantanee
from kora.models.common import utcnow
from kora.models.organization import FiscalYear
from kora.purchases.budgets import commitments_by_budget
from kora.tenancy.deps import EntriesRead, EntriesWrite
from kora.tenancy.module_config import require_enabled_module
from kora.tenancy.modules import Module

router = APIRouter(prefix="/companies/{company_id}", tags=["états comptables"])

_ERRORS = {**TENANT_ERRORS, 422: TENANT_ERRORS[404]}


class PeriodOut(BaseModel):
    fiscal_year_id: uuid.UUID
    date_from: date
    date_to: date


class BalanceRowOut(BaseModel):
    account_id: uuid.UUID
    number: str
    label: str
    opening_debit: Money
    opening_credit: Money
    period_debit: Money
    period_credit: Money
    closing_debit: Money
    closing_credit: Money

    @classmethod
    def of(cls, row: BalanceRow) -> "BalanceRowOut":
        return cls(
            account_id=row.account_id,
            number=row.number,
            label=row.label,
            opening_debit=max(row.opening, 0),
            opening_credit=max(-row.opening, 0),
            period_debit=row.period_debit,
            period_credit=row.period_credit,
            closing_debit=max(row.closing, 0),
            closing_credit=max(-row.closing, 0),
        )


class BalanceTotals(BaseModel):
    opening_debit: Money
    opening_credit: Money
    period_debit: Money
    period_credit: Money
    closing_debit: Money
    closing_credit: Money


class TrialBalanceOut(BaseModel):
    period: PeriodOut
    rows: list[BalanceRowOut]
    totals: BalanceTotals
    # Sans objet (null) si la balance est filtrée : seule la balance complète s'équilibre.
    balanced: bool | None


@router.get("/trial-balance", responses=_ERRORS)
def trial_balance(
    tenant: EntriesRead,
    db: DbSession,
    fiscal_year_id: uuid.UUID,
    date_from: date | None = None,
    date_to: date | None = None,
    account_class: Annotated[int | None, Query(alias="class", ge=1, le=9)] = None,
    prefix: Annotated[str | None, Query(pattern=r"^[0-9]{1,12}$")] = None,
    include_zero: bool = False,
) -> TrialBalanceOut:
    """Balance à six colonnes : soldes d'ouverture, mouvements de la période, soldes de
    clôture. `balanced` est faux si la balance n'est pas équilibrée (anomalie)."""
    period = reports.resolve_period(db, tenant.company_id, fiscal_year_id, date_from, date_to)
    rows = [
        BalanceRowOut.of(r)
        for r in reports.trial_balance(
            db,
            tenant.company_id,
            period,
            AccountFilter(
                account_class=account_class, number_prefix=prefix, include_zero=include_zero
            ),
        )
    ]
    totals = BalanceTotals(
        opening_debit=sum(r.opening_debit for r in rows),
        opening_credit=sum(r.opening_credit for r in rows),
        period_debit=sum(r.period_debit for r in rows),
        period_credit=sum(r.period_credit for r in rows),
        closing_debit=sum(r.closing_debit for r in rows),
        closing_credit=sum(r.closing_credit for r in rows),
    )
    # L'équilibre n'a de sens que sur la balance complète (sans filtre de comptes).
    filtered = account_class is not None or prefix is not None
    balanced = (
        None
        if filtered
        else (
            totals.opening_debit == totals.opening_credit
            and totals.period_debit == totals.period_credit
            and totals.closing_debit == totals.closing_credit
        )
    )
    return TrialBalanceOut(
        period=PeriodOut(
            fiscal_year_id=period.fiscal_year.id, date_from=period.date_from, date_to=period.date_to
        ),
        rows=rows,
        totals=totals,
        balanced=balanced,
    )


class LedgerAccountOut(BaseModel):
    id: uuid.UUID
    number: str
    label: str


class LedgerLineOut(BaseModel):
    entry_id: uuid.UUID
    entry_date: date
    journal_code: str
    number: int | None
    reference: str | None
    label: str
    debit: Money
    credit: Money
    balance: SignedMoney


class LedgerOut(BaseModel):
    account: LedgerAccountOut
    period: PeriodOut
    opening: SignedMoney
    period_debit: Money
    period_credit: Money
    closing: SignedMoney
    items: list[LedgerLineOut]
    total: int
    limit: int
    offset: int


@router.get("/ledger", responses=_ERRORS)
def ledger(
    tenant: EntriesRead,
    db: DbSession,
    account_id: uuid.UUID,
    fiscal_year_id: uuid.UUID,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: Limit = 100,
    offset: Offset = 0,
) -> LedgerOut:
    """Grand livre d'un compte : solde d'ouverture, mouvements avec solde progressif
    (exact sur chaque page), solde de clôture.

    KF-05 : totaux et lignes sont lus sous le même instantané (REPEATABLE READ) — une
    validation concurrente entre les deux requêtes ne peut plus séparer les uns des
    autres. (La balance générale tient en une seule requête : elle est atomique.)
    """
    period = reports.resolve_period(db, tenant.company_id, fiscal_year_id, date_from, date_to)
    with lecture_instantanee(tenant.company_id) as snap:
        result = reports.account_ledger(
            snap, tenant.company_id, account_id, period, limit=limit, offset=offset
        )
    return LedgerOut(
        account=LedgerAccountOut(
            id=result.account.id, number=result.account.number, label=result.account.label
        ),
        period=PeriodOut(
            fiscal_year_id=period.fiscal_year.id, date_from=period.date_from, date_to=period.date_to
        ),
        opening=result.opening,
        period_debit=result.period_debit,
        period_credit=result.period_credit,
        closing=result.closing,
        items=[LedgerLineOut(**vars(line)) for line in result.lines],
        total=result.total_lines,
        limit=limit,
        offset=offset,
    )


class BudgetActualOut(BaseModel):
    account_id: uuid.UUID
    number: str
    budget: Money
    actual: SignedMoney
    remaining: SignedMoney
    exceeded: bool
    # V07d : identifiant, révision courante (0 = montant initial), budget au prorata
    # linéaire de la date de référence et rythme (dépassé / en avance / conforme).
    budget_id: uuid.UUID
    revision: int
    prorata_budget: Money
    pace: Literal["exceeded", "ahead", "on_track"]
    # V07e : version du profil saisonnier (0 = répartition linéaire en jours).
    phasing_version: int
    # L04 : bons de commande approuvés non encore comptabilisés (HT) et disponible
    # = budget - réalisé - engagé (négatif en cas de dépassement).
    committed: Money
    available: SignedMoney


@router.get("/budget-actuals", responses=_ERRORS)
def budget_actuals(
    tenant: EntriesRead,
    db: DbSession,
    fiscal_year_id: uuid.UUID,
    as_of: date | None = None,
) -> list[BudgetActualOut]:
    """Budgets (dernière révision), charges comptabilisées et rythme de consommation.

    `as_of` (défaut : aujourd'hui) fixe la date du prorata, bornée à l'exercice ; le
    prorata suit le profil saisonnier s'il existe (V07e), sinon il est linéaire."""
    rows = read_budget_actuals(db, tenant.user, tenant.company_id, fiscal_year_id)
    year = db.scalars(
        select(FiscalYear).where(
            FiscalYear.tenant_id == tenant.company_id, FiscalYear.id == fiscal_year_id
        )
    ).one()
    reference = as_of or utcnow().date()  # Guinée : UTC+0
    budget_ids = [row.budget_id for row in rows if row.budget_id is not None]
    phasings = current_phasings(db, tenant.company_id, budget_ids)
    commitments = commitments_by_budget(db, tenant.company_id, budget_ids)
    result = []
    for row in rows:
        if row.budget_id is None:
            raise RuntimeError("Budget sans identifiant.")
        version, weights = phasings.get(row.budget_id, (0, None))
        committed = commitments.get(row.budget_id, (0, 0))[0]
        prorata = phased_prorata(
            row.budget, weights, start=year.start_date, end=year.end_date, as_of=reference
        )
        result.append(
            BudgetActualOut(
                account_id=row.account_id,
                number=row.number,
                budget=row.budget,
                actual=row.actual,
                remaining=row.remaining,
                exceeded=row.exceeded,
                budget_id=row.budget_id,
                revision=row.revision,
                prorata_budget=prorata,
                pace=pace(budget=row.budget, actual=row.actual, prorata=prorata).value,
                phasing_version=version,
                committed=committed,
                available=row.budget - row.actual - committed,
            )
        )
    return result


class BudgetMonthOut(BaseModel):
    month: str
    actual: SignedMoney
    budget: Money  # V07e : part du mois (profil saisonnier, sinon linéaire en jours)


class BudgetMonthlyRowOut(BaseModel):
    account_id: uuid.UUID
    budget_id: uuid.UUID
    phasing_version: int
    weights: list[int] | None  # profil courant ; None = linéaire
    months: list[BudgetMonthOut]


class BudgetMonthlyOut(BaseModel):
    months: list[str]
    rows: list[BudgetMonthlyRowOut]


@router.get("/budget-actuals/monthly", responses=_ERRORS)
def budget_actuals_monthly(
    tenant: EntriesRead, db: DbSession, fiscal_year_id: uuid.UUID
) -> BudgetMonthlyOut:
    """Budget et réalisé mensuels des comptes budgétés (tous les mois, zéros inclus)."""
    year, actuals = read_monthly_actuals(db, tenant.user, tenant.company_id, fiscal_year_id)
    months = exercise_months(year.start_date, year.end_date)
    by_account: dict[uuid.UUID, dict[str, int]] = {}
    for item in actuals:
        by_account.setdefault(item.account_id, {})[item.month] = item.actual
    budgeted = read_budget_actuals(db, tenant.user, tenant.company_id, fiscal_year_id)
    phasings = current_phasings(
        db, tenant.company_id, [row.budget_id for row in budgeted if row.budget_id is not None]
    )
    rows = []
    for row in budgeted:
        if row.budget_id is None:
            raise RuntimeError("Budget sans identifiant.")
        version, weights = phasings.get(row.budget_id, (0, None))
        shares = monthly_budgets(row.budget, weights, start=year.start_date, end=year.end_date)
        rows.append(
            BudgetMonthlyRowOut(
                account_id=row.account_id,
                budget_id=row.budget_id,
                phasing_version=version,
                weights=list(weights) if weights is not None else None,
                months=[
                    BudgetMonthOut(
                        month=m, actual=by_account.get(row.account_id, {}).get(m, 0), budget=share
                    )
                    for m, share in zip(months, shares, strict=True)
                ],
            )
        )
    return BudgetMonthlyOut(months=list(months), rows=rows)


class BudgetRevisionCreate(RequestBody):
    amount: Money
    reason: str = Field(min_length=3, max_length=500)
    expected_revision: int = Field(ge=0)


class BudgetRevisionCreated(BaseModel):
    revision: int


@router.post(
    "/budgets/{budget_id}/revisions",
    responses=WRITE_ERRORS,
    status_code=status.HTTP_201_CREATED,
)
def revise_expense_budget(
    tenant: EntriesWrite, db: DbSession, budget_id: uuid.UUID, body: BudgetRevisionCreate
) -> BudgetRevisionCreated:
    """Révise un budget (motif obligatoire, audité) ; le montant initial est conservé."""
    revision = revise_budget(
        db,
        tenant.user,
        tenant.company_id,
        budget_id,
        amount=body.amount,
        reason=body.reason,
        expected_revision=body.expected_revision,
    )
    db.commit()
    return BudgetRevisionCreated(revision=revision)


class BudgetPhasingCreate(RequestBody):
    weights: list[Annotated[int, Field(ge=0, le=1_000_000)]] = Field(min_length=1, max_length=24)
    expected_version: int = Field(ge=0)


class BudgetPhasingCreated(BaseModel):
    version: int


@router.post(
    "/budgets/{budget_id}/phasings",
    responses=WRITE_ERRORS,
    status_code=status.HTTP_201_CREATED,
)
def phase_expense_budget(
    tenant: EntriesWrite, db: DbSession, budget_id: uuid.UUID, body: BudgetPhasingCreate
) -> BudgetPhasingCreated:
    """Définit le profil saisonnier (un poids par mois de l'exercice, audité)."""
    version = set_phasing(
        db,
        tenant.user,
        tenant.company_id,
        budget_id,
        weights=body.weights,
        expected_version=body.expected_version,
    )
    db.commit()
    return BudgetPhasingCreated(version=version)


class BudgetCreate(RequestBody):
    fiscal_year_id: uuid.UUID
    account_id: uuid.UUID
    amount: Money


class BudgetCreated(BaseModel):
    id: uuid.UUID


@router.post("/budgets", responses=WRITE_ERRORS, status_code=status.HTTP_201_CREATED)
def create_expense_budget(tenant: EntriesWrite, db: DbSession, body: BudgetCreate) -> BudgetCreated:
    """Crée un budget annuel de charges sans écriture comptable."""
    budget_id = create_budget(
        db,
        tenant.user,
        tenant.company_id,
        fiscal_year_id=body.fiscal_year_id,
        account_id=body.account_id,
        amount=body.amount,
    )
    db.commit()
    return BudgetCreated(id=budget_id)


class BudgetDimensionOut(BaseModel):
    id: uuid.UUID
    kind: BudgetDimensionKind
    code: str
    label: str
    is_active: bool


class BudgetDimensionPage(BaseModel):
    items: list[BudgetDimensionOut]
    limit: int
    offset: int


class BudgetDimensionCreate(RequestBody):
    kind: BudgetDimensionKind
    code: str = Field(min_length=1, max_length=64)
    label: str = Field(min_length=1, max_length=200)


class BudgetDimensionCreated(BaseModel):
    id: uuid.UUID


@router.get("/budgets/dimensions", responses=TENANT_ERRORS)
def list_budget_dimensions(
    tenant: EntriesRead,
    db: DbSession,
    kind: BudgetDimensionKind | None = None,
    active_only: bool = False,
    limit: Annotated[int, Query(ge=1, le=200)] = 200,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> BudgetDimensionPage:
    """Catalogue des dimensions (projet / département / site) ; hors budgets par compte."""
    require_enabled_module(db, tenant.company_id, Module.BUDGETS)
    rows = list_dimensions(
        db,
        tenant.user,
        tenant.company_id,
        kind=kind,
        active_only=active_only,
        limit=limit,
        offset=offset,
    )
    return BudgetDimensionPage(
        items=[
            BudgetDimensionOut(
                id=row.id,
                kind=BudgetDimensionKind(row.kind),
                code=row.code,
                label=row.label,
                is_active=row.is_active,
            )
            for row in rows
        ],
        limit=limit,
        offset=offset,
    )


@router.post(
    "/budgets/dimensions",
    responses=WRITE_ERRORS,
    status_code=status.HTTP_201_CREATED,
)
def create_budget_dimension(
    tenant: EntriesWrite, db: DbSession, body: BudgetDimensionCreate
) -> BudgetDimensionCreated:
    """Ajoute une dimension budgétaire (code normalisé unique par nature) ; audité."""
    require_enabled_module(db, tenant.company_id, Module.BUDGETS)
    dimension_id = create_dimension(
        db,
        tenant.user,
        tenant.company_id,
        kind=body.kind,
        code=body.code,
        label=body.label,
    )
    db.commit()
    return BudgetDimensionCreated(id=dimension_id)
