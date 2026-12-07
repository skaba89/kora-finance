"""Comparaison annuelle des budgets et des charges comptabilisées."""

import uuid
from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from kora.accounting.budget_revision import current_amounts
from kora.core.errors import ForbiddenError, NotFoundError
from kora.db.tenant import bind_tenant
from kora.models.accounting import Account
from kora.models.budgets import ExpenseBudget
from kora.models.identity import User
from kora.models.ledger import EntryStatus, JournalEntry, JournalLine
from kora.models.organization import FiscalYear
from kora.tenancy.access import resolve_role
from kora.tenancy.permissions import Permission, permissions_for


@dataclass(frozen=True)
class BudgetActual:
    account_id: uuid.UUID
    number: str
    budget: int
    actual: int
    # V07d : budget courant = dernière révision (0 = montant initial). Hors égalité :
    # deux lectures du même état comparent montants et réalisé, pas l'identifiant.
    budget_id: uuid.UUID | None = field(default=None, compare=False)
    revision: int = field(default=0, compare=False)

    @property
    def remaining(self) -> int:
        return self.budget - self.actual

    @property
    def exceeded(self) -> bool:
        return self.actual > self.budget


def read_budget_actuals(
    session: Session, user: User, company_id: uuid.UUID, fiscal_year_id: uuid.UUID
) -> tuple[BudgetActual, ...]:
    """Les reprises de charges peuvent donner un réalisé négatif : ne pas le tronquer."""
    role = resolve_role(session, user, company_id)
    if role is None:
        raise NotFoundError("Dossier introuvable.")
    if not user.is_active or Permission.ENTRIES_READ not in permissions_for(role):
        raise ForbiddenError("Votre rôle ne permet pas cette action.")
    bind_tenant(session, company_id)
    year = session.scalar(
        select(FiscalYear.id).where(
            FiscalYear.id == fiscal_year_id, FiscalYear.tenant_id == company_id
        )
    )
    if year is None:
        raise NotFoundError("Exercice introuvable.")
    actuals = (
        select(
            JournalLine.account_id.label("account_id"),
            (func.sum(JournalLine.debit) - func.sum(JournalLine.credit)).label("actual"),
        )
        .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
        .where(
            JournalLine.tenant_id == company_id,
            JournalEntry.tenant_id == company_id,
            JournalEntry.fiscal_year_id == fiscal_year_id,
            JournalEntry.status == EntryStatus.POSTED,
        )
        .group_by(JournalLine.account_id)
        .subquery()
    )
    revised = current_amounts(company_id)
    rows = session.execute(
        select(
            ExpenseBudget.account_id,
            Account.number,
            func.coalesce(revised.c.amount, ExpenseBudget.amount),
            func.coalesce(actuals.c.actual, 0),
            ExpenseBudget.id,
            func.coalesce(revised.c.revision, 0),
        )
        .join(Account, Account.id == ExpenseBudget.account_id)
        .outerjoin(actuals, actuals.c.account_id == ExpenseBudget.account_id)
        .outerjoin(revised, revised.c.budget_id == ExpenseBudget.id)
        .where(
            ExpenseBudget.tenant_id == company_id,
            ExpenseBudget.fiscal_year_id == fiscal_year_id,
            Account.tenant_id == company_id,
        )
        .order_by(Account.number, Account.id)
    )
    return tuple(
        BudgetActual(account_id, number, int(budget), int(actual), budget_id, int(revision))
        for account_id, number, budget, actual, budget_id, revision in rows
    )
