"""Brique préparatoire isolée, sans mutation des données."""

from dataclasses import dataclass


@dataclass(frozen=True)
class BudgetDimension:
    project: str
    department: str

    def __post_init__(self) -> None:
        if not self.project.strip() or not self.department.strip():
            raise ValueError("Dimension vide.")
