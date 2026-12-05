"""Consultation des ventilations analytiques sans modification comptable."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.core.errors import ForbiddenError, NotFoundError
from kora.db.tenant import bind_tenant
from kora.models.analytics import AnalyticAllocation
from kora.models.identity import User
from kora.models.ledger import EntryStatus, JournalEntry, JournalLine
from kora.tenancy.access import resolve_role
from kora.tenancy.permissions import Permission, permissions_for


def read_allocation(
    session: Session, user: User, company_id: uuid.UUID, line_id: uuid.UUID
) -> dict[uuid.UUID, int]:
    role = resolve_role(session, user, company_id)
    if role is None:
        raise NotFoundError("Dossier introuvable.")
    if not user.is_active or Permission.ENTRIES_READ not in permissions_for(role):
        raise ForbiddenError("Votre rôle ne permet pas cette action.")
    bind_tenant(session, company_id)
    found = session.scalar(
        select(JournalLine.id)
        .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
        .where(
            JournalLine.id == line_id,
            JournalLine.tenant_id == company_id,
            JournalEntry.tenant_id == company_id,
            JournalEntry.status == EntryStatus.POSTED,
        )
    )
    if found is None:
        raise NotFoundError("Ligne validée introuvable.")
    rows = session.execute(
        select(AnalyticAllocation.center_id, AnalyticAllocation.amount)
        .where(
            AnalyticAllocation.tenant_id == company_id,
            AnalyticAllocation.line_id == line_id,
        )
        .order_by(AnalyticAllocation.center_id)
    )
    return {center_id: amount for center_id, amount in rows}
