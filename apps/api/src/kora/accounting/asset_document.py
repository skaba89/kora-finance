"""Document d'amortissement prévisionnel, sans écriture comptable."""

from datetime import datetime

from kora.accounting.asset_schedule import asset_schedule
from kora.exports.document import Column, Document, Section


def depreciation_document(
    *,
    company_name: str,
    identifiers: str,
    currency: str,
    generated_at: datetime,
    code: str,
    label: str,
    cost: int,
    residual: int,
    periods: int,
) -> Document:
    schedule = asset_schedule(cost=cost, residual=residual, periods=periods)
    section = Section(
        f"{code} — {label}",
        [
            Column("Période", "number", 10),
            Column("Dotation", "amount", 18),
            Column("Cumul", "amount", 18),
            Column("Valeur nette", "amount", 18),
        ],
    )
    for row in schedule:
        section.add(row.period, row.expense, row.accumulated, row.carrying_amount)
    section.add("Total", cost - residual, cost - residual, residual, style="total")
    return Document(
        title="Tableau d'amortissement prévisionnel",
        company_name=company_name,
        identifiers=identifiers,
        period=f"{periods} périodes",
        currency=currency,
        generated_at=generated_at,
        sections=[section],
        notes=["Simulation linéaire : aucune écriture comptable générée."],
    )
