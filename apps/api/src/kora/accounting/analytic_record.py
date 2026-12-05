"""Ventilation additive des lignes validées, sans mutation du grand livre."""

import uuid
from collections.abc import Mapping

from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.accounting.analytic_preview import preview_allocation
from kora.audit.service import record_event
from kora.core.errors import ConflictError, ForbiddenError, NotFoundError
from kora.db.tenant import bind_tenant
from kora.models.analytics import AnalyticAllocation
from kora.models.identity import User
from kora.models.ledger import EntryStatus, JournalEntry, JournalLine
from kora.tenancy.access import resolve_role
from kora.tenancy.permissions import Permission, permissions_for


def record_allocation(
    session: Session,
    user: User,
    company_id: uuid.UUID,
    line_id: uuid.UUID,
    *,
    weights: Mapping[uuid.UUID, int],
) -> dict[uuid.UUID, int]:
    """Enregistrement unique ; la transaction et son commit appartiennent à l'appelant."""
    role = resolve_role(session, user, company_id)
    if role is None:
        raise NotFoundError("Dossier introuvable.")
    if not user.is_active or Permission.ENTRIES_WRITE not in permissions_for(role):
        raise ForbiddenError("Votre rôle ne permet pas cette action.")
    bind_tenant(session, company_id)
    line = session.scalar(
        select(JournalLine)
        .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
        .where(
            JournalLine.id == line_id,
            JournalLine.tenant_id == company_id,
            JournalEntry.tenant_id == company_id,
            JournalEntry.status == EntryStatus.POSTED,
        )
        .with_for_update(of=JournalLine)
    )
    if line is None:
        raise NotFoundError("Ligne validée introuvable.")
    existing = session.scalar(
        select(AnalyticAllocation.line_id)
        .where(
            AnalyticAllocation.tenant_id == company_id,
            AnalyticAllocation.line_id == line_id,
        )
        .limit(1)
    )
    if existing is not None:
        raise ConflictError("Cette ligne est déjà ventilée.")
    amounts = preview_allocation(
        session, user, company_id, amount=line.debit - line.credit, weights=weights
    )
    with session.begin_nested():
        for center_id, amount in amounts.items():
            session.add(
                AnalyticAllocation(
                    tenant_id=company_id, line_id=line_id, center_id=center_id, amount=amount
                )
            )
        record_event(
            session,
            action="analytic_allocation.created",
            entity_type="journal_line",
            entity_id=line_id,
            actor_user_id=user.id,
            payload={"amounts": {str(key): value for key, value in amounts.items()}},
        )
    return amounts
