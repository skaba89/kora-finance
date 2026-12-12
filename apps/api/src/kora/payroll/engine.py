"""Calcul pur d'un bulletin simulé : contrat + éléments variables → montants figés.

Conventions (à valider par un expert-comptable guinéen, aucune exonération supposée) :
- tout gain (prime, indemnité, heures supplémentaires) entre dans le brut ;
- l'absence, saisie en montant, diminue le brut ;
- avance et autre retenue diminuent le net à payer, jamais le brut ;
- aucun prorata : le salaire de base du contrat est repris en entier, un avertissement
  signale les mois incomplets.
"""

import calendar
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any, Protocol

from kora.core.errors import BusinessRuleError
from kora.fiscal.payroll import Payslip, compute_payslip
from kora.fiscal.rules import FiscalRule, NoRuleError, RuleNotUsableError, rule_at

GAIN_KINDS = ("PRIME", "INDEMNITE", "HEURES_SUPPLEMENTAIRES")
ITEM_KINDS = (*GAIN_KINDS, "ABSENCE", "AVANCE", "AUTRE_RETENUE")
ITEM_LABELS = {
    "PRIME": "Prime",
    "INDEMNITE": "Indemnité",
    "HEURES_SUPPLEMENTAIRES": "Heures supplémentaires",
    "ABSENCE": "Absence",
    "AVANCE": "Avance sur salaire",
    "AUTRE_RETENUE": "Autre retenue",
}

WARNINGS = {
    "ENTRY_DURING_MONTH": (
        "Entrée en cours de mois : salaire de base du contrat repris en entier, sans prorata. "
        "Ajuster par une absence en montant si nécessaire."
    ),
    "EXIT_DURING_MONTH": (
        "Sortie en cours de mois : salaire de base du contrat repris en entier, sans prorata. "
        "Ajuster par une absence en montant si nécessaire."
    ),
    "CONTRACT_PARTIAL_MONTH": (
        "Le contrat ne couvre pas tout le mois : salaire de base repris en entier, sans prorata."
    ),
    "SEVERAL_CONTRACTS": (
        "Plusieurs contrats dans le mois : seul le dernier est retenu, sans prorata."
    ),
    "CONTRACT_KIND_UNVERIFIED": (
        "Régime social et fiscal de ce type de contrat non vérifié : règles générales appliquées."
    ),
    "BELOW_CNSS_FLOOR": (
        "Brut inférieur au plancher CNSS publié : sa portée n'est pas établie, il n'est pas "
        "appliqué."
    ),
    "ITEMS_TO_VALIDATE": (
        "Éléments variables intégrés sans exonération ni majoration : traitement à valider par "
        "un expert-comptable guinéen."
    ),
}


class ContractLike(Protocol):
    @property
    def id(self) -> uuid.UUID: ...
    @property
    def kind(self) -> str: ...
    @property
    def starts_on(self) -> date: ...
    @property
    def ends_on(self) -> date | None: ...


@dataclass(frozen=True)
class ItemTotals:
    gains: int = 0
    absences: int = 0
    advances: int = 0
    other_deductions: int = 0


@dataclass(frozen=True)
class SlipFigures:
    base_salary: int
    gains: int
    absences: int
    gross: int
    cnss_base: int
    cnss_employee: int
    cnss_employer: int
    rts_base: int
    rts: int
    vf: int
    net: int
    advances: int
    other_deductions: int
    net_payable: int
    employer_cost: int


def month_bounds(period: date) -> tuple[date, date]:
    last = calendar.monthrange(period.year, period.month)[1]
    return period.replace(day=1), period.replace(day=last)


def sum_items(items: Iterable[tuple[str, int]]) -> ItemTotals:
    totals = dict.fromkeys(("gains", "absences", "advances", "other_deductions"), 0)
    for kind, amount in items:
        if kind not in ITEM_KINDS or type(amount) is not int or amount <= 0:
            raise ValueError("Élément variable invalide.")
        if kind in GAIN_KINDS:
            totals["gains"] += amount
        elif kind == "ABSENCE":
            totals["absences"] += amount
        elif kind == "AVANCE":
            totals["advances"] += amount
        else:
            totals["other_deductions"] += amount
    return ItemTotals(**totals)


def _simulate(gross: int, period: date) -> Payslip:
    try:
        return compute_payslip(gross, period, allow_secondary=True)
    except NoRuleError as exc:
        raise BusinessRuleError(
            f"Aucune règle de paie applicable pour {period:%m/%Y} : calcul impossible."
        ) from exc
    except RuleNotUsableError as exc:
        raise BusinessRuleError(str(exc)) from exc


def compute_slip(base_salary: int, items: ItemTotals, period: date) -> SlipFigures:
    """Montants d'un bulletin ; refus si le brut ou le net à payer est négatif."""
    gross = base_salary + items.gains - items.absences
    if gross < 0:
        raise BusinessRuleError("Les absences dépassent le salaire et les gains : brut négatif.")
    slip = _simulate(gross, period)
    net_payable = slip.net - items.advances - items.other_deductions
    if net_payable < 0:
        raise BusinessRuleError("Les avances et retenues dépassent le net : net à payer négatif.")
    return SlipFigures(
        base_salary=base_salary,
        gains=items.gains,
        absences=items.absences,
        gross=gross,
        cnss_base=slip.cnss_base,
        cnss_employee=slip.cnss_employee,
        cnss_employer=slip.cnss_employer,
        rts_base=slip.rts_base,
        rts=slip.rts,
        vf=slip.vf,
        net=slip.net,
        advances=items.advances,
        other_deductions=items.other_deductions,
        net_payable=net_payable,
        employer_cost=slip.employer_cost,
    )


def _frozen_rule(rule: FiscalRule) -> dict[str, Any]:
    source = rule.sources[0]
    return {
        "code": rule.code,
        "label": rule.label,
        "status": rule.status.value,
        "effective_from": rule.effective_from.isoformat(),
        "source_title": source.title,
        "source_url": source.url,
        "source_article": source.article,
        "rate_bp": rule.rate_bp,
        "brackets": [{"upper": b.upper, "rate_bp": b.rate_bp} for b in rule.brackets],
        "amounts": [{"key": key, "value": value} for key, value in rule.amounts],
    }


def frozen_rules(period: date) -> list[dict[str, Any]]:
    """Règles réellement consommées par le moteur pour ce mois, avec leurs valeurs."""
    return [_frozen_rule(rule_at(ref.code, period)) for ref in _simulate(0, period).rules_used]


def _cnss_floor(period: date) -> int | None:
    try:
        return rule_at("CNSS_PLANCHER", period).amount("montant")
    except NoRuleError:
        return None


def active_contracts[C: ContractLike](
    contracts: Sequence[C], hired_on: date, left_on: date | None, period: date
) -> list[C]:
    """Contrats touchant à la fois le mois et la présence du salarié, du plus ancien au plus
    récent. Le dernier est celui retenu pour le lot."""
    first, last = month_bounds(period)
    start = max(first, hired_on)
    end = min(last, left_on) if left_on else last
    if start > end:
        return []
    return sorted(
        (c for c in contracts if c.starts_on <= end and (c.ends_on is None or c.ends_on >= start)),
        key=lambda c: c.starts_on,
    )


def amount_warnings(figures: SlipFigures, period: date) -> list[str]:
    """Avertissements qui ne dépendent que des montants."""
    codes = []
    floor = _cnss_floor(period)
    if floor is not None and figures.gross < floor:
        codes.append("BELOW_CNSS_FLOOR")
    if figures.gains or figures.absences or figures.advances or figures.other_deductions:
        codes.append("ITEMS_TO_VALIDATE")
    return codes


def slip_warnings(
    contracts: Sequence[ContractLike],
    hired_on: date,
    left_on: date | None,
    period: date,
    figures: SlipFigures,
) -> list[str]:
    """Codes d'avertissement d'un bulletin ; `contracts` vient de `active_contracts`."""
    first, last = month_bounds(period)
    retained = contracts[-1]
    codes = []
    if first < hired_on <= last:
        codes.append("ENTRY_DURING_MONTH")
    if left_on is not None and first <= left_on < last:
        codes.append("EXIT_DURING_MONTH")
    if len(contracts) > 1:
        codes.append("SEVERAL_CONTRACTS")
    elif retained.starts_on > max(first, hired_on) or (
        retained.ends_on is not None and retained.ends_on < min(last, left_on or last)
    ):
        codes.append("CONTRACT_PARTIAL_MONTH")
    if retained.kind not in ("CDI", "CDD"):
        codes.append("CONTRACT_KIND_UNVERIFIED")
    return codes + amount_warnings(figures, period)
