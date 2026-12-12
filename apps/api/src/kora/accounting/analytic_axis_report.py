"""Rapport de marge d'un axe analytique : produits, charges et marge par valeur.

Un rapport = un axe : chaque axe répartit la totalité des mêmes lignes, additionner
deux axes compterait donc chaque montant deux fois. Le total de l'axe (valeurs + non
ventilé) est comparé au grand livre, relu par une requête qui ignore l'analytique.

Périmètre : écritures validées des classes 6 (charges) et 7 (produits), datées dans la
période. La classe 8 (hors activités ordinaires) n'est pas ventilable : la marge n'est
donc pas le résultat net.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from sqlalchemy import ColumnElement, Select, case, func, literal, or_, select
from sqlalchemy.orm import Session

from kora.accounting.analytic_axis_access import MAX_VALUES, authorize, get_axis
from kora.accounting.analytic_axis_allocation import current_axis_allocations
from kora.accounting.analytic_lines import ALLOCABLE_CLASSES
from kora.accounting.reports import Period, resolve_period
from kora.core.errors import BusinessRuleError, NotFoundError
from kora.db.snapshot import lecture_instantanee
from kora.exports.document import Column, Document, Section
from kora.models.accounting import Account
from kora.models.analytics import AnalyticAxis, AnalyticAxisShare, AnalyticAxisValue
from kora.models.common import utcnow
from kora.models.identity import Company, User
from kora.models.ledger import EntryStatus, JournalEntry, JournalLine
from kora.tenancy.permissions import Permission


@dataclass(frozen=True)
class Margin:
    """Produits = crédit - débit (classe 7) ; charges = débit - crédit (classe 6)."""

    income: int = 0
    expenses: int = 0

    @property
    def margin(self) -> int:
        return self.income - self.expenses

    def __add__(self, other: "Margin") -> "Margin":
        return Margin(self.income + other.income, self.expenses + other.expenses)


@dataclass(frozen=True)
class ValueMargin:
    value_id: uuid.UUID
    code: str
    label: str
    amounts: Margin


@dataclass(frozen=True)
class AxisReport:
    axis: AnalyticAxis
    date_from: date
    date_to: date
    rows: tuple[ValueMargin, ...]
    # Valeurs exclues par le filtre, regroupées ; None sans filtre.
    other_values: Margin | None
    unallocated: Margin
    total: Margin
    ledger: Margin

    @property
    def reconciled(self) -> bool:
        return self.total == self.ledger


def _sums(amount: ColumnElement[int]) -> tuple[ColumnElement[int], ColumnElement[int]]:
    """(produits, charges) à partir d'un montant signé débit - crédit."""
    zero = literal(0)
    return (
        func.coalesce(func.sum(case((Account.number.startswith("7"), -amount), else_=zero)), 0),
        func.coalesce(func.sum(case((Account.number.startswith("6"), amount), else_=zero)), 0),
    )


def _in_scope[*Ts](query: Select[*Ts], company_id: uuid.UUID, period: Period) -> Select[*Ts]:
    return (
        query.join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
        .join(Account, Account.id == JournalLine.account_id)
        .where(
            JournalLine.tenant_id == company_id,
            JournalEntry.tenant_id == company_id,
            Account.tenant_id == company_id,
            JournalEntry.fiscal_year_id == period.fiscal_year.id,
            JournalEntry.status == EntryStatus.POSTED,
            JournalEntry.entry_date.between(period.date_from, period.date_to),
            or_(*(Account.number.startswith(prefix) for prefix in ALLOCABLE_CLASSES)),
        )
    )


def axis_report(
    session: Session,
    user: User,
    company_id: uuid.UUID,
    axis_id: uuid.UUID,
    *,
    fiscal_year_id: uuid.UUID,
    date_from: date | None,
    date_to: date | None,
    value_ids: Sequence[uuid.UUID] = (),
) -> AxisReport:
    """À lire sous instantané (plusieurs requêtes) : voir `read_axis_report`."""
    authorize(session, user, company_id, Permission.ENTRIES_READ)
    axis = get_axis(session, company_id, axis_id)
    period = resolve_period(session, company_id, fiscal_year_id, date_from, date_to)
    selected = set(value_ids)
    if len(selected) > MAX_VALUES:
        raise BusinessRuleError("Nombre de valeurs invalide.")
    values = session.scalars(
        select(AnalyticAxisValue)
        .where(AnalyticAxisValue.tenant_id == company_id, AnalyticAxisValue.axis_id == axis_id)
        .order_by(AnalyticAxisValue.code, AnalyticAxisValue.id)
    ).all()
    if not selected <= {v.id for v in values}:
        raise NotFoundError("Valeur introuvable sur cet axe.")

    current = current_axis_allocations(company_id, axis_id)
    by_value = {
        value_id: Margin(int(income), int(expenses))
        for value_id, income, expenses in session.execute(
            _in_scope(
                select(AnalyticAxisShare.value_id, *_sums(AnalyticAxisShare.amount.expression))
                .select_from(JournalLine)
                .join(current, current.c.line_id == JournalLine.id)
                .join(
                    AnalyticAxisShare, AnalyticAxisShare.allocation_id == current.c.allocation_id
                ),
                company_id,
                period,
            )
            .where(AnalyticAxisShare.tenant_id == company_id)
            .group_by(AnalyticAxisShare.value_id)
        )
    }
    signed = JournalLine.debit - JournalLine.credit
    unallocated = Margin(
        *map(
            int,
            session.execute(
                _in_scope(
                    select(*_sums(signed))
                    .select_from(JournalLine)
                    .outerjoin(current, current.c.line_id == JournalLine.id),
                    company_id,
                    period,
                ).where(current.c.line_id.is_(None))
            ).one(),
        )
    )
    # Contrôle indépendant : le grand livre seul, sans aucune table analytique.
    ledger = Margin(
        *map(
            int,
            session.execute(
                _in_scope(select(*_sums(signed)).select_from(JournalLine), company_id, period)
            ).one(),
        )
    )
    rows: list[ValueMargin] = []
    others = Margin()
    for value in values:
        amounts = by_value.get(value.id, Margin())
        if not selected or value.id in selected:
            rows.append(ValueMargin(value.id, value.code, value.label, amounts))
        else:
            others += amounts
    return AxisReport(
        axis=axis,
        date_from=period.date_from,
        date_to=period.date_to,
        rows=tuple(rows),
        other_values=others if selected else None,
        unallocated=unallocated,
        total=sum(by_value.values(), unallocated),
        ledger=ledger,
    )


def read_axis_report(
    user: User,
    company_id: uuid.UUID,
    axis_id: uuid.UUID,
    *,
    fiscal_year_id: uuid.UUID,
    date_from: date | None,
    date_to: date | None,
    value_ids: Sequence[uuid.UUID] = (),
) -> AxisReport:
    """Rapport lu sous un unique instantané (KF-05) : total et grand livre comparables."""
    with lecture_instantanee(company_id) as session:
        return axis_report(
            session, user, company_id, axis_id,
            fiscal_year_id=fiscal_year_id, date_from=date_from, date_to=date_to,
            value_ids=value_ids,
        )  # fmt: skip


def axis_report_document(report: AxisReport, company: Company) -> Document:
    section = Section(
        f"Axe {report.axis.code} — {report.axis.label}",
        [
            Column("Code", width=14),
            Column("Valeur", width=32),
            Column("Produits", "amount", 18),
            Column("Charges", "amount", 18),
            Column("Marge", "amount", 18),
        ],
    )

    def add(code: str, label: str, amounts: Margin, *, total: bool = False) -> None:
        section.add(
            code, label, amounts.income, amounts.expenses, amounts.margin,
            style="total" if total else "normal",
        )  # fmt: skip

    for row in report.rows:
        add(row.code, row.label, row.amounts)
    if report.other_values is not None:
        add("", "Autres valeurs (hors filtre)", report.other_values)
    add("", "Non ventilé", report.unallocated)
    add("", "Total de l'axe", report.total, total=True)
    add("", "Contrôle : grand livre (classes 6 et 7)", report.ledger)
    return Document(
        title="Marge par axe analytique",
        company_name=company.legal_name,
        identifiers=" ".join(v for v in (company.rccm or "", company.nif or "") if v),
        period=f"{report.date_from:%d/%m/%Y} — {report.date_to:%d/%m/%Y}",
        currency=company.currency,
        generated_at=utcnow(),
        sections=[section],
        notes=[
            "Total de l'axe rapproché du grand livre."
            if report.reconciled
            else "ATTENTION : le total de l'axe diffère du grand livre.",
            "Écritures validées des classes 6 et 7 ; la classe 8 n'est pas comprise : "
            "la marge n'est pas le résultat net.",
            "Chaque axe répartit les mêmes montants : ne pas additionner plusieurs axes.",
        ],
    )
