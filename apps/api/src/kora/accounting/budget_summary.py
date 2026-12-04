"""Synthèse budgétaire sans accès au grand livre."""

from dataclasses import dataclass

from kora.accounting.budget_variance import BudgetVariance, expense_variance


@dataclass(frozen=True)
class BudgetItem:
    code: str
    budget: int
    actual: int


@dataclass(frozen=True)
class BudgetSummary:
    budget: int
    actual: int
    variance: BudgetVariance
    exceeded_codes: tuple[str, ...]


def summarize_budget(items: tuple[BudgetItem, ...]) -> BudgetSummary:
    seen: set[str] = set()
    exceeded: list[str] = []
    budget = actual = 0
    for item in items:
        if not item.code.strip() or item.code in seen:
            raise ValueError("Code budgétaire vide ou dupliqué.")
        seen.add(item.code)
        variance = expense_variance(budget=item.budget, actual=item.actual)
        if variance.exceeded:
            exceeded.append(item.code)
        budget += item.budget
        actual += item.actual
    return BudgetSummary(
        budget, actual, expense_variance(budget=budget, actual=actual), tuple(exceeded)
    )
