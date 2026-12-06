"""Rapport des ventilations analytiques enregistrées, sans mutation."""

from datetime import datetime

from kora.accounting.analytic_totals import CenterTotal
from kora.exports.document import Column, Document, Section


def analytic_document(
    rows: tuple[CenterTotal, ...],
    *,
    company_name: str,
    identifiers: str,
    currency: str,
    period: str,
    generated_at: datetime,
) -> Document:
    section = Section(
        "Ventilations par centre",
        [
            Column("Code", width=12),
            Column("Centre", width=30),
            Column("Solde ventilé", "amount", 20),
        ],
    )
    for row in rows:
        section.add(row.code, row.label, row.amount)
    section.add("", "Total ventilé", sum(row.amount for row in rows), style="total")
    return Document(
        title="Rapport analytique",
        company_name=company_name,
        identifiers=identifiers,
        period=period,
        currency=currency,
        generated_at=generated_at,
        sections=[section],
        notes=[
            "Seules les ventilations enregistrées sont présentées.",
            "Ce rapport ne constitue pas un compte de résultat exhaustif.",
        ],
    )
