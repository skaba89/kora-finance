from fractions import Fraction

from hypothesis import given
from hypothesis import strategies as st

from kora.accounting.budget_variance import expense_variance


@given(
    budget=st.integers(min_value=0, max_value=10**18),
    actual=st.integers(min_value=0, max_value=10**18),
)
def test_budget_variance_preserves_exact_amounts(budget: int, actual: int) -> None:
    result = expense_variance(budget=budget, actual=actual)
    assert result.remaining + actual == budget
    assert result.exceeded == (actual > budget)
    assert result.consumption == (Fraction(actual, budget) if budget else None)
