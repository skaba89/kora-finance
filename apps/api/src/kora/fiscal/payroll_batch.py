"""Préparation collective de paie, strictement en simulation."""

from dataclasses import dataclass
from datetime import date

from kora.fiscal.payroll import Payslip, compute_payslip
from kora.fiscal.rules import RULES, FiscalRule


@dataclass(frozen=True)
class PayrollBatch:
    period: date
    slips: tuple[Payslip, ...]
    gross: int
    net: int
    employee_contributions: int
    employer_contributions: int
    tax_withheld: int
    employer_levy: int
    employer_cost: int
    simulation: bool = True


def simulate_payroll_batch(
    salaries: tuple[int, ...],
    period: date,
    *,
    rules: tuple[FiscalRule, ...] = RULES,
) -> PayrollBatch:
    """Agrège des bulletins provisoires sans persistance ni écriture comptable."""
    if not salaries or len(salaries) > 1000:
        raise ValueError("Entre 1 et 1000 salaires requis.")
    slips = tuple(
        compute_payslip(gross, period, allow_secondary=True, rules=rules)
        for gross in salaries
    )
    return PayrollBatch(
        period=period,
        slips=slips,
        gross=sum(slip.gross for slip in slips),
        net=sum(slip.net for slip in slips),
        employee_contributions=sum(slip.cnss_employee for slip in slips),
        employer_contributions=sum(slip.cnss_employer for slip in slips),
        tax_withheld=sum(slip.rts for slip in slips),
        employer_levy=sum(slip.vf for slip in slips),
        employer_cost=sum(slip.employer_cost for slip in slips),
    )
