"""Comparaison des dépenses budgétées et réalisées en unités entières."""

from dataclasses import dataclass
from fractions import Fraction


@dataclass(frozen=True)
class BudgetVariance:
    remaining: int
    consumption: Fraction | None
    exceeded: bool


def expense_variance(*, budget: int, actual: int) -> BudgetVariance:
    if type(budget) is not int or type(actual) is not int:
        raise ValueError("Montants entiers requis.")
    if budget < 0 or actual < 0:
        raise ValueError("Montants négatifs non admis.")
    return BudgetVariance(
        remaining=budget - actual,
        consumption=Fraction(actual, budget) if budget else None,
        exceeded=actual > budget,
    )
