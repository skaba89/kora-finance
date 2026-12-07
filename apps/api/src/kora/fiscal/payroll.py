"""Bulletin de paie mensuel pur d'un salarié (C08-A).

Calcul en GNF entiers, taux en points de base, arrondi au franc inférieur :
- assiette CNSS = min(brut, plafond) ; plancher appliqué seulement sur option
  (portée non établie, voir rules.CNSS_PLANCHER) ;
- CNSS salariale 5 %, patronale 18 % (source secondaire : simulation seulement,
  tant qu'une validation explicite n'est pas enregistrée) ;
- RTS par tranches sur (brut - CNSS salariale) (CGI art. 58 et 63) ;
- versement forfaitaire 6 % du brut (CGI art. 201) ;
- net = brut - CNSS salariale - RTS ; coût employeur = brut + CNSS patronale + VF.
"""

from dataclasses import dataclass
from datetime import date

from kora.fiscal.rules import (
    RULES,
    FiscalRule,
    apply_rate,
    ensure_usable,
    progressive,
    rule_at,
)


@dataclass(frozen=True)
class RuleRef:
    code: str
    status: str
    url: str
    article: str


@dataclass(frozen=True)
class Payslip:
    period: date
    gross: int
    cnss_base: int
    cnss_employee: int
    cnss_employer: int
    rts_base: int
    rts: int
    vf: int
    net: int
    employer_cost: int
    simulation: bool  # True : au moins une règle à source secondaire utilisée
    rules_used: tuple[RuleRef, ...]


def _ref(rule: FiscalRule) -> RuleRef:
    source = rule.sources[0]
    return RuleRef(rule.code, rule.status.value, source.url, source.article)


def compute_payslip(
    gross: int,
    period: date,
    *,
    allow_secondary: bool = False,
    apply_cnss_floor: bool = False,
    rules: tuple[FiscalRule, ...] = RULES,
) -> Payslip:
    """Bulletin du mois de `period` ; RuleNotUsableError si une règle n'est pas utilisable."""
    if type(gross) is not int or gross < 0:
        raise ValueError("Salaire brut entier positif requis.")
    used = [
        rule_at(code, period, rules)
        for code in ("CNSS_SALARIE", "CNSS_EMPLOYEUR", "CNSS_PLAFOND", "RTS_BAREME", "VF_TAUX")
    ]
    floor_rule = rule_at("CNSS_PLANCHER", period, rules) if apply_cnss_floor else None
    if floor_rule is not None:
        used.append(floor_rule)
    simulation = any([ensure_usable(rule, allow_secondary=allow_secondary) for rule in used])
    by_code = {rule.code: rule for rule in used}

    cnss_base = min(gross, by_code["CNSS_PLAFOND"].amount("montant"))
    if floor_rule is not None:
        cnss_base = max(cnss_base, floor_rule.amount("montant"))
    employee_rate = by_code["CNSS_SALARIE"].rate_bp
    employer_rate = by_code["CNSS_EMPLOYEUR"].rate_bp
    vf_rate = by_code["VF_TAUX"].rate_bp
    if employee_rate is None or employer_rate is None or vf_rate is None:
        raise ValueError("Règle de taux incomplète.")
    cnss_employee = apply_rate(cnss_base, employee_rate)
    cnss_employer = apply_rate(cnss_base, employer_rate)
    rts_base = max(gross - cnss_employee, 0)
    rts = progressive(rts_base, by_code["RTS_BAREME"].brackets)
    vf = apply_rate(gross, vf_rate)
    return Payslip(
        period=period,
        gross=gross,
        cnss_base=cnss_base,
        cnss_employee=cnss_employee,
        cnss_employer=cnss_employer,
        rts_base=rts_base,
        rts=rts,
        vf=vf,
        net=gross - cnss_employee - rts,
        employer_cost=gross + cnss_employer + vf,
        simulation=simulation,
        rules_used=tuple(_ref(rule) for rule in used),
    )
