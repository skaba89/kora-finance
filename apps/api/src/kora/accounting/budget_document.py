"""Rapport budgétaire annuel, sans mutation du grand livre."""

from datetime import datetime

from kora.accounting.budget_actuals import BudgetActual
from kora.exports.document import Column, Document, Section


def budget_document(
    rows: tuple[BudgetActual, ...],
    *,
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
    return Document(
        title="Suivi budgétaire",
        company_name=company_name,
        identifiers=identifiers,
        period=period,
        currency=currency,
        generated_at=generated_at,
        sections=[section],
        notes=[
            "Seuls les comptes budgétés sont présentés.",
            "Un disponible négatif indique un dépassement.",
        ],
    )
