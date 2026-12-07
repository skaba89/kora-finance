"""Rythme de consommation des budgets (V07d) : prorata linéaire et réalisé mensuel.

Le prorata est **linéaire en jours** sur l'exercice : il ignore la saisonnalité
(une charge annuelle payée en janvier paraîtra « en avance »). C'est un signal de
pilotage, pas une règle comptable ; il est présenté comme tel à l'écran.
"""

import uuid
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from sqlalchemy import extract, func, select
from sqlalchemy.orm import Session

from kora.core.errors import ForbiddenError, NotFoundError
from kora.db.tenant import bind_tenant
from kora.models.budgets import ExpenseBudget
from kora.models.identity import User
from kora.models.ledger import EntryStatus, JournalEntry, JournalLine
from kora.models.organization import FiscalYear
from kora.tenancy.access import resolve_role
from kora.tenancy.permissions import Permission, permissions_for


class BudgetPace(StrEnum):
    EXCEEDED = "exceeded"  # réalisé > budget annuel
    AHEAD = "ahead"  # réalisé > budget au prorata de la date, budget non dépassé
    ON_TRACK = "on_track"


def prorata_budget(amount: int, *, start: date, end: date, as_of: date) -> int:
    """Budget consommable à `as_of` inclus, arrondi à l'unité inférieure (entiers)."""
    if type(amount) is not int or amount < 0 or end < start:
        raise ValueError("Budget ou exercice invalide.")
    total = (end - start).days + 1
    elapsed = min(max((as_of - start).days + 1, 0), total)
    return amount * elapsed // total


def pace(*, budget: int, actual: int, prorata: int) -> BudgetPace:
    if actual > budget:
        return BudgetPace.EXCEEDED
    if actual > prorata:
        return BudgetPace.AHEAD
    return BudgetPace.ON_TRACK


@dataclass(frozen=True)
class MonthlyActual:
    account_id: uuid.UUID
    month: str  # AAAA-MM
    actual: int


def exercise_months(start: date, end: date) -> tuple[str, ...]:
    months: list[str] = []
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        months.append(f"{year:04d}-{month:02d}")
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return tuple(months)


def read_monthly_actuals(
    session: Session, user: User, company_id: uuid.UUID, fiscal_year_id: uuid.UUID
) -> tuple[FiscalYear, tuple[MonthlyActual, ...]]:
    """Réalisé (débit - crédit, écritures validées) par mois des seuls comptes budgétés."""
    role = resolve_role(session, user, company_id)
    if role is None:
        raise NotFoundError("Dossier introuvable.")
    if not user.is_active or Permission.ENTRIES_READ not in permissions_for(role):
        raise ForbiddenError("Votre rôle ne permet pas cette action.")
    bind_tenant(session, company_id)
    year = session.scalar(
        select(FiscalYear).where(
            FiscalYear.id == fiscal_year_id, FiscalYear.tenant_id == company_id
        )
    )
    if year is None:
        raise NotFoundError("Exercice introuvable.")
    year_part = extract("year", JournalEntry.entry_date)
    month_part = extract("month", JournalEntry.entry_date)
    rows = session.execute(
        select(
            JournalLine.account_id,
            year_part,
            month_part,
            func.sum(JournalLine.debit) - func.sum(JournalLine.credit),
        )
        .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
        .join(
            ExpenseBudget,
            (ExpenseBudget.account_id == JournalLine.account_id)
            & (ExpenseBudget.fiscal_year_id == fiscal_year_id),
        )
        .where(
            JournalLine.tenant_id == company_id,
            JournalEntry.tenant_id == company_id,
            ExpenseBudget.tenant_id == company_id,
            JournalEntry.fiscal_year_id == fiscal_year_id,
            JournalEntry.status == EntryStatus.POSTED,
        )
        .group_by(JournalLine.account_id, year_part, month_part)
        .order_by(JournalLine.account_id, year_part, month_part)
    )
    return year, tuple(
        MonthlyActual(account_id, f"{int(y):04d}-{int(m):02d}", int(amount))
        for account_id, y, m, amount in rows
    )
