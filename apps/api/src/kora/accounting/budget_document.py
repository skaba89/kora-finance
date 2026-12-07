"""Rapport budgétaire annuel, sans mutation du grand livre."""

from dataclasses import dataclass
from datetime import datetime

from kora.accounting.budget_actuals import BudgetActual
from kora.exports.document import Column, Document, Section


@dataclass(frozen=True)
class MonthlyBudgetLine:
    """V07f : part mensuelle du budget (profil V07e ou linéaire) et réalisé du mois."""

    month: str  # AAAA-MM
    number: str
    budget: int
    actual: int


def budget_document(
    rows: tuple[BudgetActual, ...],
    *,
    monthly: tuple[MonthlyBudgetLine, ...] = (),
    company_name: str,
    identifiers: str,
    currency: str,
    period: str,
    generated_at: datetime,
) -> Document:
    section = Section(
        "Budgets de charges",
        [
            Column("Compte", width=14),
            Column("Budget", "amount", 18),
            Column("Réalisé", "amount", 18),
            Column("Disponible", "amount", 18),
        ],
    )
    for row in rows:
        section.add(row.number, row.budget, row.actual, row.remaining)
    budget = sum(row.budget for row in rows)
    actual = sum(row.actual for row in rows)
    section.add("Total", budget, actual, budget - actual, style="total")
    sections = [section]
    notes = [
        "Seuls les comptes budgétés sont présentés.",
        "Un disponible négatif indique un dépassement.",
    ]
    if monthly:
        detail = Section(
            "Budget et réalisé mensuels",
            [
                Column("Mois", width=10),
                Column("Compte", width=14),
                Column("Budget du mois", "amount", 18),
                Column("Réalisé du mois", "amount", 18),
                Column("Écart", "amount", 18),
            ],
        )
        for line in monthly:
            detail.add(line.month, line.number, line.budget, line.actual, line.budget - line.actual)
        month_budget = sum(line.budget for line in monthly)
        month_actual = sum(line.actual for line in monthly)
        detail.add(
            "Total", "", month_budget, month_actual, month_budget - month_actual, style="total"
        )
        sections.append(detail)
        notes.append(
            "Part mensuelle : profil saisonnier du budget s'il existe, sinon répartition "
            "linéaire en jours ; signal de pilotage, sans écriture comptable."
        )
    return Document(
        title="Suivi budgétaire",
        company_name=company_name,
        identifiers=identifiers,
        period=period,
        currency=currency,
        generated_at=generated_at,
        sections=sections,
        notes=notes,
    )
