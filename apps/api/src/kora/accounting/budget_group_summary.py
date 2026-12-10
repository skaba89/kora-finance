"""Regroupement budgétaire préparatoire, sans accès au grand livre."""

from dataclasses import dataclass

from kora.accounting.budget_summary import BudgetItem, BudgetSummary, summarize_budget


@dataclass(frozen=True)
class GroupedBudgetItem:
    group: str
    item: BudgetItem


@dataclass(frozen=True)
class GroupBudgetSummary:
    group: str
    summary: BudgetSummary


def summarize_groups(items: tuple[GroupedBudgetItem, ...]) -> tuple[GroupBudgetSummary, ...]:
    """Chaque couple groupe/code est unique ; aucune ligne n'est comptée deux fois."""
    grouped: dict[str, list[BudgetItem]] = {}
    for entry in items:
        group = entry.group.strip()
        if not group:
            raise ValueError("Groupe budgétaire vide.")
        grouped.setdefault(group, []).append(entry.item)
    return tuple(
        GroupBudgetSummary(group, summarize_budget(tuple(grouped[group])))
        for group in sorted(grouped)
    )
