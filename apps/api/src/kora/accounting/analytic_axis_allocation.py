"""Ventilation versionnée d'une ligne validée sur un axe, sans mutation du grand livre.

Chaque (ligne, axe) a sa propre suite de versions en ajout seul : 1 = initiale, puis
corrections motivées. Les axes sont indépendants et jamais cumulés : chacun répartit
la totalité du montant signé de la ligne (débit - crédit). PostgreSQL revérifie la
réconciliation au commit (déclencheur différé de la migration 0054).

Exercice clôturé : ventilation et correction refusées. L'exercice est verrouillé en
partage avant la ligne : une clôture concurrente attend, ou est vue comme faite.
"""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session
from sqlalchemy.sql import Subquery

from kora.accounting.analytic_allocation import allocate_amount
from kora.accounting.analytic_axis_access import authorize, check_weights, get_axis
from kora.accounting.analytic_axis_templates import template_weights
from kora.accounting.analytic_lines import ALLOCABLE_CLASSES
from kora.audit.service import record_event
from kora.core.errors import BusinessRuleError, ConflictError, NotFoundError
from kora.models.accounting import Account
from kora.models.analytics import AnalyticAxisAllocation, AnalyticAxisShare, AnalyticAxisValue
from kora.models.identity import User
from kora.models.ledger import EntryStatus, JournalEntry, JournalLine
from kora.models.organization import FiscalYear, FiscalYearStatus
from kora.tenancy.permissions import Permission


@dataclass(frozen=True)
class AxisShare:
    value_id: uuid.UUID
    weight: int
    amount: int


@dataclass(frozen=True)
class AxisVersion:
    version: int
    reason: str | None
    template_id: uuid.UUID | None
    created_at: datetime
    shares: tuple[AxisShare, ...]


def current_axis_allocations(company_id: uuid.UUID, axis_id: uuid.UUID) -> Subquery:
    """Version courante par ligne (line_id, allocation_id) pour un seul axe."""
    allocation = AnalyticAxisAllocation
    latest = (
        select(allocation.line_id, func.max(allocation.version).label("version"))
        .where(allocation.tenant_id == company_id, allocation.axis_id == axis_id)
        .group_by(allocation.line_id)
        .subquery()
    )
    return (
        select(allocation.line_id, allocation.id.label("allocation_id"))
        .join(
            latest,
            (latest.c.line_id == allocation.line_id) & (latest.c.version == allocation.version),
        )
        .where(allocation.tenant_id == company_id, allocation.axis_id == axis_id)
        .subquery("current_axis_allocations")
    )


def _locked_line(session: Session, company_id: uuid.UUID, line_id: uuid.UUID) -> int:
    """Verrouille la ligne et renvoie son montant signé ; refuse un exercice clôturé."""
    found = session.execute(
        select(JournalEntry.fiscal_year_id, Account.number)
        .select_from(JournalLine)
        .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
        .join(Account, Account.id == JournalLine.account_id)
        .where(
            JournalLine.id == line_id,
            JournalLine.tenant_id == company_id,
            JournalEntry.tenant_id == company_id,
            Account.tenant_id == company_id,
            JournalEntry.status == EntryStatus.POSTED,
        )
    ).first()
    if found is None:
        raise NotFoundError("Ligne validée introuvable.")
    fiscal_year_id, account_number = found
    if not account_number.startswith(ALLOCABLE_CLASSES):
        raise BusinessRuleError("Seules les lignes des classes 6 et 7 se ventilent sur un axe.")
    status = session.scalar(
        select(FiscalYear.status)
        .where(FiscalYear.tenant_id == company_id, FiscalYear.id == fiscal_year_id)
        .with_for_update(read=True)
    )
    if status != FiscalYearStatus.OPEN:
        raise BusinessRuleError("Exercice clôturé : ventilation non modifiable.")
    debit, credit = session.execute(
        select(JournalLine.debit, JournalLine.credit)
        .where(JournalLine.tenant_id == company_id, JournalLine.id == line_id)
        .with_for_update()
    ).one()
    return int(debit) - int(credit)


def _versions(
    session: Session, company_id: uuid.UUID, axis_id: uuid.UUID, line_id: uuid.UUID
) -> tuple[AxisVersion, ...]:
    """De la plus récente à l'initiale."""
    allocations = list(
        session.scalars(
            select(AnalyticAxisAllocation)
            .where(
                AnalyticAxisAllocation.tenant_id == company_id,
                AnalyticAxisAllocation.axis_id == axis_id,
                AnalyticAxisAllocation.line_id == line_id,
            )
            .order_by(AnalyticAxisAllocation.version.desc())
        )
    )
    shares: dict[uuid.UUID, list[AxisShare]] = {a.id: [] for a in allocations}
    for row in session.scalars(
        select(AnalyticAxisShare)
        .join(AnalyticAxisValue, AnalyticAxisValue.id == AnalyticAxisShare.value_id)
        .where(
            AnalyticAxisShare.tenant_id == company_id,
            AnalyticAxisValue.tenant_id == company_id,
            AnalyticAxisShare.allocation_id.in_(shares),
        )
        .order_by(AnalyticAxisValue.code)  # ordre lisible et stable, jamais celui des UUID
    ):
        shares[row.allocation_id].append(AxisShare(row.value_id, row.weight, row.amount))
    return tuple(
        AxisVersion(a.version, a.reason, a.template_id, a.created_at, tuple(shares[a.id]))
        for a in allocations
    )


def read_versions(
    session: Session, user: User, company_id: uuid.UUID, axis_id: uuid.UUID, line_id: uuid.UUID
) -> tuple[AxisVersion, ...]:
    """Historique complet, version courante en tête ; vide si la ligne n'est pas ventilée."""
    authorize(session, user, company_id, Permission.ENTRIES_READ)
    get_axis(session, company_id, axis_id)
    found = session.scalar(
        select(JournalLine.id)
        .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
        .join(Account, Account.id == JournalLine.account_id)
        .where(
            JournalLine.id == line_id,
            JournalLine.tenant_id == company_id,
            JournalEntry.tenant_id == company_id,
            Account.tenant_id == company_id,
            JournalEntry.status == EntryStatus.POSTED,
            or_(*(Account.number.startswith(prefix) for prefix in ALLOCABLE_CLASSES)),
        )
    )
    if found is None:
        raise NotFoundError("Ligne validée introuvable.")
    return _versions(session, company_id, axis_id, line_id)


def _record(
    session: Session,
    user: User,
    company_id: uuid.UUID,
    axis_id: uuid.UUID,
    line_id: uuid.UUID,
    *,
    weights: Mapping[uuid.UUID, int] | None,
    template_id: uuid.UUID | None,
    reason: str | None,
    expected_version: int,
) -> AxisVersion:
    authorize(session, user, company_id, Permission.ENTRIES_WRITE)
    axis = get_axis(session, company_id, axis_id, active=True)
    if (weights is None) == (template_id is None):
        raise BusinessRuleError("Indiquez soit des poids, soit un modèle.")
    amount = _locked_line(session, company_id, line_id)
    # Sous le verrou de la ligne : deux enregistrements concurrents sont sérialisés.
    current = int(
        session.scalar(
            select(func.coalesce(func.max(AnalyticAxisAllocation.version), 0)).where(
                AnalyticAxisAllocation.tenant_id == company_id,
                AnalyticAxisAllocation.axis_id == axis_id,
                AnalyticAxisAllocation.line_id == line_id,
            )
        )
        or 0
    )
    if expected_version == 0 and current > 0:
        raise ConflictError("Cette ligne est déjà ventilée sur cet axe.")
    if expected_version > 0 and current == 0:
        raise BusinessRuleError("Ligne non ventilée : utilisez la ventilation initiale.")
    if current != expected_version:
        raise ConflictError("Ventilation corrigée entre-temps ; actualisez avant de réessayer.")
    if template_id is not None:
        weights = template_weights(session, company_id, axis_id, template_id)
    if weights is None:  # exclu par le contrôle d'exclusivité ci-dessus
        raise BusinessRuleError("Poids manquants.")
    check_weights(session, company_id, axis_id, weights)
    ids = sorted(weights)  # ordre déterministe : départage les restes égaux
    amounts = allocate_amount(amount, [weights[value_id] for value_id in ids])
    shares = tuple(
        AxisShare(value_id, weights[value_id], part)
        for value_id, part in zip(ids, amounts, strict=True)
    )
    previous = _versions(session, company_id, axis_id, line_id)[0].shares if current else ()
    if {s.value_id: s.amount for s in previous} == {s.value_id: s.amount for s in shares}:
        raise BusinessRuleError("La correction est identique à la ventilation courante.")
    allocation = AnalyticAxisAllocation(
        tenant_id=company_id,
        axis_id=axis_id,
        line_id=line_id,
        version=current + 1,
        reason=reason,
        template_id=template_id,
        created_by_user_id=user.id,
    )
    session.add(allocation)
    session.flush()
    for share in shares:
        session.add(
            AnalyticAxisShare(
                tenant_id=company_id,
                axis_id=axis_id,
                allocation_id=allocation.id,
                value_id=share.value_id,
                weight=share.weight,
                amount=share.amount,
            )
        )
    session.flush()
    payload: dict[str, object] = {
        "axis": axis.code,
        "version": allocation.version,
        "template_id": str(template_id) if template_id else None,
        "to": {str(s.value_id): s.amount for s in shares},
    }
    if current:
        payload["reason"] = reason
        payload["from"] = {str(s.value_id): s.amount for s in previous}
    record_event(
        session,
        action=f"analytic_axis_allocation.{'corrected' if current else 'created'}",
        entity_type="journal_line",
        entity_id=line_id,
        actor_user_id=user.id,
        payload=payload,
    )
    return AxisVersion(allocation.version, reason, template_id, allocation.created_at, shares)


def allocate_line(
    session: Session,
    user: User,
    company_id: uuid.UUID,
    axis_id: uuid.UUID,
    line_id: uuid.UUID,
    *,
    weights: Mapping[uuid.UUID, int] | None = None,
    template_id: uuid.UUID | None = None,
) -> AxisVersion:
    """Ventilation initiale (version 1) ; commit par l'appelant."""
    return _record(
        session, user, company_id, axis_id, line_id,
        weights=weights, template_id=template_id, reason=None, expected_version=0,
    )  # fmt: skip


def correct_line(
    session: Session,
    user: User,
    company_id: uuid.UUID,
    axis_id: uuid.UUID,
    line_id: uuid.UUID,
    *,
    reason: str,
    expected_version: int,
    weights: Mapping[uuid.UUID, int] | None = None,
    template_id: uuid.UUID | None = None,
) -> AxisVersion:
    """Nouvelle version motivée ; 409 si `expected_version` n'est plus la courante."""
    reason = " ".join(reason.split())
    if not 3 <= len(reason) <= 500:
        raise BusinessRuleError("Motif de correction requis (3 à 500 caractères).")
    if expected_version < 1:
        raise BusinessRuleError("Version attendue invalide.")
    return _record(
        session, user, company_id, axis_id, line_id,
        weights=weights, template_id=template_id, reason=reason,
        expected_version=expected_version,
    )  # fmt: skip
