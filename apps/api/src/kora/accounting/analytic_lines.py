"""Lignes validées ventilables (V08c) : charges (classe 6) et produits (classe 7).

Lecture seule : aucune ligne du grand livre n'est modifiée. Le statut « ventilée »
est déduit de la table séparée des ventilations.
"""

import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy import exists, func, or_, select
from sqlalchemy.orm import Session

from kora.core.errors import BusinessRuleError, ForbiddenError, NotFoundError
from kora.db.tenant import bind_tenant
from kora.models.accounting import Account
from kora.models.analytics import AnalyticAllocation, AnalyticAllocationCorrection
from kora.models.identity import User
from kora.models.ledger import EntryStatus, Journal, JournalEntry, JournalLine
from kora.models.organization import FiscalYear
from kora.tenancy.access import resolve_role
from kora.tenancy.permissions import Permission, permissions_for

ALLOCABLE_CLASSES = ("6", "7")


@dataclass(frozen=True)
class AllocableLine:
    line_id: uuid.UUID
    entry_date: date
    journal_code: str
    entry_number: int | None
    entry_label: str
    line_label: str | None
    account_number: str
    account_label: str
    amount: int  # débit - crédit, signé
    allocated: bool
    version: int = 0  # V08d : 0 = ventilation initiale, n = n-ième correction


@dataclass(frozen=True)
class AllocableLinePage:
    items: tuple[AllocableLine, ...]
    total: int


def list_allocable_lines(
    session: Session,
    user: User,
    company_id: uuid.UUID,
    fiscal_year_id: uuid.UUID,
    *,
    pending_only: bool,
    limit: int,
    offset: int,
) -> AllocableLinePage:
    role = resolve_role(session, user, company_id)
    if role is None:
        raise NotFoundError("Dossier introuvable.")
    if not user.is_active or Permission.ENTRIES_READ not in permissions_for(role):
        raise ForbiddenError("Votre rôle ne permet pas cette action.")
    bind_tenant(session, company_id)
    if not 1 <= limit <= 200 or offset < 0:
        raise BusinessRuleError("Pagination invalide.")
    year = session.scalar(
        select(FiscalYear.id).where(
            FiscalYear.id == fiscal_year_id, FiscalYear.tenant_id == company_id
        )
    )
    if year is None:
        raise NotFoundError("Exercice introuvable.")

    allocated = (
        exists()
        .where(
            AnalyticAllocation.tenant_id == company_id,
            AnalyticAllocation.line_id == JournalLine.id,
        )
        .correlate(JournalLine)
    )
    version = (
        select(func.coalesce(func.max(AnalyticAllocationCorrection.version), 0))
        .where(
            AnalyticAllocationCorrection.tenant_id == company_id,
            AnalyticAllocationCorrection.line_id == JournalLine.id,
        )
        .correlate(JournalLine)
        .scalar_subquery()
    )
    conditions = [
        JournalLine.tenant_id == company_id,
        JournalEntry.tenant_id == company_id,
        Account.tenant_id == company_id,
        Journal.tenant_id == company_id,
        JournalEntry.fiscal_year_id == fiscal_year_id,
        JournalEntry.status == EntryStatus.POSTED,
        or_(*(Account.number.startswith(prefix) for prefix in ALLOCABLE_CLASSES)),
    ]
    if pending_only:
        conditions.append(~allocated)

    query = (
        select(
            JournalLine.id,
            JournalEntry.entry_date,
            Journal.code,
            JournalEntry.number,
            JournalEntry.label,
            JournalLine.label.label("line_label"),
            Account.number.label("account_number"),
            Account.label.label("account_label"),
            (JournalLine.debit - JournalLine.credit).label("amount"),
            allocated.label("allocated"),
            version.label("version"),
        )
        .select_from(JournalLine)
        .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
        .join(Account, Account.id == JournalLine.account_id)
        .join(Journal, Journal.id == JournalEntry.journal_id)
        .where(*conditions)
    )
    total = int(session.scalar(select(func.count()).select_from(query.subquery())) or 0)
    rows = session.execute(
        query.order_by(
            JournalEntry.entry_date.desc(), JournalEntry.number.desc(), JournalLine.line_no
        )
        .limit(limit)
        .offset(offset)
    ).all()
    items = tuple(
        AllocableLine(
            line_id=row[0],
            entry_date=row[1],
            journal_code=row[2],
            entry_number=row[3],
            entry_label=row[4],
            line_label=row[5],
            account_number=row[6],
            account_label=row[7],
            amount=int(row[8]),
            allocated=bool(row[9]),
            version=int(row[10]),
        )
        for row in rows
    )
    return AllocableLinePage(
        items=items,
        total=total,
    )
