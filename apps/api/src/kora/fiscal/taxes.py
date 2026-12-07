"""Calculs fiscaux purs des entreprises : TVA, IS, IMF (C07-A).

Taux et bornes lus dans le registre versionné (rules.py) ; arrondi au franc
inférieur faute de règle d'arrondi sourcée.
"""

from datetime import date
from enum import StrEnum

from kora.fiscal.rules import RULES, FiscalRule, apply_rate, ensure_usable, rule_at


class IsCategory(StrEnum):
    TELECOM_BANQUE_ASSURANCE_PETROLE = "IS_TAUX_TELECOM_BANQUE_ASSURANCE_PETROLE"
    MINIER = "IS_TAUX_MINIER"
    AUTRES = "IS_TAUX_AUTRES"


class CompanySize(StrEnum):
    """Catégories pour lesquelles l'art. 244 fixe un minimum et un maximum d'IMF."""

    MOYENNE = "moyenne"
    GRANDE = "grande"


def _rate(rule: FiscalRule) -> int:
    ensure_usable(rule)
    if rule.rate_bp is None:
        raise ValueError(f"Règle « {rule.code} » sans taux.")
    return rule.rate_bp


def vat_amount(
    base: int, on: date, *, zero_rated: bool = False, rules: tuple[FiscalRule, ...] = RULES
) -> int:
    """TVA due sur une base hors taxe (taux normal, ou zéro : art. 373-II)."""
    code = "TVA_TAUX_ZERO" if zero_rated else "TVA_TAUX_NORMAL"
    return apply_rate(base, _rate(rule_at(code, on, rules)))


def corporate_tax(
    profit: int, category: IsCategory, on: date, *, rules: tuple[FiscalRule, ...] = RULES
) -> int:
    """IS sur le bénéfice imposable ; fraction inférieure à 1 000 GNF négligée (art. 229-I)."""
    if type(profit) is not int:
        raise ValueError("Bénéfice entier requis.")
    rate = _rate(rule_at(category.value, on, rules))
    if profit <= 0:
        return 0
    return apply_rate(profit // 1_000 * 1_000, rate)


def minimum_tax(
    prior_turnover: int, size: CompanySize, on: date, *, rules: tuple[FiscalRule, ...] = RULES
) -> int:
    """IMF : 0,5 % du chiffre d'affaires N-1, borné selon la taille (art. 244)."""
    rule = rule_at("IMF", on, rules)
    amount = apply_rate(prior_turnover, _rate(rule))
    return min(max(amount, rule.amount(f"min_{size.value}")), rule.amount(f"max_{size.value}"))
