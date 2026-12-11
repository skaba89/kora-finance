from kora.accounting.budget_dimension import BudgetDimension


def test_contract() -> None:
    assert BudgetDimension("A", "B") != BudgetDimension("B", "A")
