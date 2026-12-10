import pytest

from kora.accounting.budget_group_summary import GroupedBudgetItem, summarize_groups
from kora.accounting.budget_summary import BudgetItem


def test_group_totals() -> None:
    result = summarize_groups(
        (
            GroupedBudgetItem("B", BudgetItem("601", 200, 150)),
            GroupedBudgetItem("A", BudgetItem("601", 100, 120)),
            GroupedBudgetItem("A", BudgetItem("602", 50, 20)),
        )
    )
    assert tuple(row.group for row in result) == ("A", "B")
    assert sum(row.summary.budget for row in result) == 350
    assert sum(row.summary.actual for row in result) == 290
    assert result[0].summary.exceeded_codes == ("601",)


def test_duplicate_in_group() -> None:
    item = BudgetItem("601", 100, 20)
    with pytest.raises(ValueError, match="dupliqué"):
        summarize_groups((GroupedBudgetItem("A", item), GroupedBudgetItem(" A ", item)))


def test_empty_group() -> None:
    with pytest.raises(ValueError, match="Groupe budgétaire vide"):
        summarize_groups((GroupedBudgetItem(" ", BudgetItem("601", 100, 20)),))
