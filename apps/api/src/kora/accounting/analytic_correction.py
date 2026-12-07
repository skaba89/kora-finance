"""Correction versionnée d'une ventilation analytique (V08d), sans écriture comptable.

La ventilation initiale n'est jamais modifiée ; chaque correction ajoute une version
numérotée avec motif obligatoire et parts recalculées (montant de la ligne conservé
à l'unité). Concurrence optimiste sur la version affichée (409). Exercice clôturé :
correction refusée, pour ne pas modifier un état analytique arrêté.
"""

import uuid
from collections.abc import Mapping

from sqlalchemy import exists, func, select, union_all
from sqlalchemy.orm import Session
from sqlalchemy.sql import Subquery

from kora.accounting.analytic_preview import preview_allocation
from kora.audit.service import record_event
from kora.core.errors import BusinessRuleError, ConflictError, ForbiddenError, NotFoundError
from kora.db.tenant import bind_tenant
from kora.models.analytics import (
    AnalyticAllocation,
    AnalyticAllocationCorrection,
    AnalyticCorrectionShare,
)
from kora.models.identity import User
from kora.models.ledger import EntryStatus, JournalEntry, JournalLine
from kora.models.organization import FiscalYear, FiscalYearStatus
from kora.tenancy.access import resolve_role
from kora.tenancy.permissions import Permission, permissions_for


def current_shares(company_id: uuid.UUID) -> Subquery:
    """Parts courantes (line_id, center_id, amount) : dernière correction, sinon initiale."""
    correction = AnalyticAllocationCorrection
    latest = (
        select(correction.line_id, func.max(correction.version).label("version"))
        .where(correction.tenant_id == company_id)
        .group_by(correction.line_id)
        .subquery()
    )
    corrected = (
        select(
            correction.line_id.label("line_id"),
            AnalyticCorrectionShare.center_id.label("center_id"),
            AnalyticCorrectionShare.amount.label("amount"),
        )
        .join(AnalyticCorrectionShare, AnalyticCorrectionShare.correction_id == correction.id)
        .join(
            latest,
            (latest.c.line_id == correction.line_id) & (latest.c.version == correction.version),
        )
        .where(
            correction.tenant_id == company_id,
            AnalyticCorrectionShare.tenant_id == company_id,
        )
    )
    initial = select(
        AnalyticAllocation.line_id.label("line_id"),
        AnalyticAllocation.center_id.label("center_id"),
        AnalyticAllocation.amount.label("amount"),
    ).where(
        AnalyticAllocation.tenant_id == company_id,
        ~exists().where(
            correction.tenant_id == company_id,
            correction.line_id == AnalyticAllocation.line_id,
        ),
    )
    return union_all(corrected, initial).subquery("current_shares")


def current_version(session: Session, company_id: uuid.UUID, line_id: uuid.UUID) -> int:
    """0 = ventilation initiale."""
    return int(
        session.scalar(
            select(func.coalesce(func.max(AnalyticAllocationCorrection.version), 0)).where(
                AnalyticAllocationCorrection.tenant_id == company_id,
                AnalyticAllocationCorrection.line_id == line_id,
            )
        )
        or 0
    )


def correct_allocation(
    session: Session,
    user: User,
    company_id: uuid.UUID,
    line_id: uuid.UUID,
    *,
    weights: Mapping[uuid.UUID, int],
    reason: str,
    expected_version: int,
) -> tuple[int, dict[uuid.UUID, int]]:
    """Renvoie (version, parts) ; commit par l'appelant."""
    role = resolve_role(session, user, company_id)
    if role is None:
        raise NotFoundError("Dossier introuvable.")
    if not user.is_active or Permission.ENTRIES_WRITE not in permissions_for(role):
        raise ForbiddenError("Votre rôle ne permet pas cette action.")
    bind_tenant(session, company_id)
    reason = " ".join(reason.split())
    if not 3 <= len(reason) <= 500:
        raise BusinessRuleError("Motif de correction requis (3 à 500 caractères).")
    found = session.execute(
        select(JournalLine, FiscalYear.status)
        .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
        .join(
            FiscalYear,
            (FiscalYear.id == JournalEntry.fiscal_year_id)
            & (FiscalYear.tenant_id == JournalEntry.tenant_id),
        )
        .where(
            JournalLine.id == line_id,
            JournalLine.tenant_id == company_id,
            JournalEntry.tenant_id == company_id,
            JournalEntry.status == EntryStatus.POSTED,
        )
        .with_for_update(of=JournalLine)
    ).first()
    if found is None:
        raise NotFoundError("Ligne validée introuvable.")
    line, year_status = found
    if year_status != FiscalYearStatus.OPEN:
        raise BusinessRuleError("Exercice clôturé : ventilation non corrigeable.")
    shares = current_shares(company_id)
    previous = {
        center_id: int(amount)
        for center_id, amount in session.execute(
            select(shares.c.center_id, shares.c.amount).where(shares.c.line_id == line_id)
        )
    }
    if not previous:
        raise BusinessRuleError("Ligne non ventilée : utilisez la ventilation initiale.")
    current = current_version(session, company_id, line_id)
    if current != expected_version:
        raise ConflictError("Ventilation corrigée entre-temps ; actualisez avant de réessayer.")
    amounts = preview_allocation(
        session, user, company_id, amount=line.debit - line.credit, weights=weights
    )
    if amounts == previous:
        raise BusinessRuleError("La correction est identique à la ventilation courante.")
    version = current + 1
    with session.begin_nested():
        correction = AnalyticAllocationCorrection(
            tenant_id=company_id,
            line_id=line_id,
            version=version,
            reason=reason,
            created_by_user_id=user.id,
        )
        session.add(correction)
        session.flush()
        for center_id, amount in amounts.items():
            session.add(
                AnalyticCorrectionShare(
                    tenant_id=company_id,
                    correction_id=correction.id,
                    center_id=center_id,
                    amount=amount,
                )
            )
        record_event(
            session,
            action="analytic_allocation.corrected",
            entity_type="journal_line",
            entity_id=line_id,
            actor_user_id=user.id,
            payload={
                "version": version,
                "reason": reason,
                "from": {str(k): v for k, v in sorted(previous.items())},
                "to": {str(k): v for k, v in sorted(amounts.items())},
            },
        )
    return version, amounts
