"""Totaux des ventilations par centre et exercice, sans modification du grand livre."""

import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from kora.accounting.analytic_correction import current_shares
from kora.core.errors import ForbiddenError, NotFoundError
from kora.db.tenant import bind_tenant
from kora.models.analytics import AnalyticCenter
from kora.models.identity import User
from kora.models.ledger import EntryStatus, JournalEntry, JournalLine
from kora.models.organization import FiscalYear
from kora.tenancy.access import resolve_role
from kora.tenancy.permissions import Permission, permissions_for


@dataclass(frozen=True)
class CenterTotal:
    center_id: uuid.UUID
    code: str
    label: str
    amount: int


def read_center_totals(
    session: Session, user: User, company_id: uuid.UUID, fiscal_year_id: uuid.UUID
) -> tuple[CenterTotal, ...]:
    """Solde signé des seules ventilations enregistrées ; pas un résultat exhaustif."""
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
    shares = current_shares(company_id)  # V08d : dernière correction, sinon initiale
    rows = session.execute(
        select(
            AnalyticCenter.id,
            AnalyticCenter.code,
            AnalyticCenter.label,
            func.sum(shares.c.amount),
        )
        .join(shares, shares.c.center_id == AnalyticCenter.id)
        .join(JournalLine, JournalLine.id == shares.c.line_id)
        .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
        .where(
            AnalyticCenter.tenant_id == company_id,
            JournalLine.tenant_id == company_id,
            JournalEntry.tenant_id == company_id,
            JournalEntry.fiscal_year_id == fiscal_year_id,
            JournalEntry.status == EntryStatus.POSTED,
        )
        .group_by(AnalyticCenter.id, AnalyticCenter.code, AnalyticCenter.label)
        .order_by(AnalyticCenter.code, AnalyticCenter.id)
    )
    return tuple(
        CenterTotal(center_id, code, label, int(amount)) for center_id, code, label, amount in rows
    )
