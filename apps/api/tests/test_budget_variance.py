from fractions import Fraction

import pytest

from kora.accounting.budget_variance import BudgetVariance, expense_variance


def test_variance() -> None:
    assert expense_variance(budget=100, actual=25) == BudgetVariance(75, Fraction(1, 4), False)
    assert expense_variance(budget=100, actual=120) == BudgetVariance(-20, Fraction(6, 5), True)
    assert expense_variance(budget=100, actual=100) == BudgetVariance(0, Fraction(1), False)


def test_zero_budget() -> None:
    assert expense_variance(budget=0, actual=0) == BudgetVariance(0, None, False)
    assert expense_variance(budget=0, actual=10) == BudgetVariance(-10, None, True)


@pytest.mark.parametrize(("budget", "actual"), [(-1, 0), (0, -1), (True, 1), (1, True)])
def test_invalid_amounts(budget: int, actual: int) -> None:
    with pytest.raises(ValueError, match=r"entiers|négatifs"):
        expense_variance(budget=budget, actual=actual)
