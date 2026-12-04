"""Document de financement interne, sans publication ni accès aux données."""

from datetime import datetime
from fractions import Fraction

from kora.accounting.funding_snapshot import from_statements
from kora.accounting.statements import REFERENCE, Statements
from kora.exports.document import Column, Document, Section


def _ratio(value: Fraction | None) -> str:
    return str(value) if value is not None else "Non défini"


def funding_document(
    statements: Statements,
    *,
    company_name: str,
    identifiers: str,
    currency: str,
    generated_at: datetime,
) -> Document:
    indicators = from_statements(statements)
    section = Section("Indicateurs financiers", [Column("Indicateur", width=28), Column("Valeur")])
    section.add("Ratio de liquidité (fraction exacte)", _ratio(indicators.liquidity))
    section.add("Marge nette (fraction exacte)", _ratio(indicators.net_margin))
    amounts = Section("Montants", [Column("Indicateur"), Column("Montant", "amount")])
    amounts.add("Actif courant net", indicators.net_current_assets, style="total")
    amounts.add("Chiffre d'affaires", statements.amount("XB"), style="total")
    amounts.add("Résultat net", statements.net_result, style="total")
    return Document(
        title="Dossier de financement — synthèse",
        company_name=company_name,
        identifiers=identifiers,
        period=f"Arrêté au {statements.date_to:%d/%m/%Y}",
        currency=currency,
        generated_at=generated_at,
        sections=[section, amounts],
        notes=[
            f"Référentiel : {REFERENCE}",
            "Indicateurs descriptifs à valider par un expert-comptable.",
            "Ce document ne constitue pas une décision de crédit.",
        ],
    )
