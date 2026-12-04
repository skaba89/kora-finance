from fractions import Fraction

import pytest

from kora.accounting.budget_summary import BudgetItem, summarize_budget


def test_synthese_budget() -> None:
    result = summarize_budget((BudgetItem("A", 100, 120), BudgetItem("B", 100, 30)))
    assert (result.budget, result.actual) == (200, 150)
    assert result.variance.consumption == Fraction(3, 4)
    assert result.variance.remaining == 50
    assert not result.variance.exceeded
    assert result.exceeded_codes == ("A",)


def test_synthese_vide() -> None:
    result = summarize_budget(())
    assert result.variance.consumption is None
    assert result.exceeded_codes == ()


def test_code_duplique() -> None:
    with pytest.raises(ValueError, match="dupliqué"):
        summarize_budget((BudgetItem("A", 1, 0), BudgetItem("A", 2, 0)))
