"""Calcul linéaire en unités monétaires entières, sans écriture comptable.

Échéances de périodes complètes uniquement. Aucun prorata fiscal implicite.
"""


def linear_schedule(*, cost: int, residual: int, periods: int) -> tuple[int, ...]:
    """Répartit la base amortissable, sans perte d'unité ni dépassement."""
    if type(cost) is not int or type(residual) is not int or type(periods) is not int:
        raise ValueError("Des entiers sont requis.")
    if not 0 <= residual <= cost or not 1 <= periods <= 1200:
        raise ValueError("Paramètres d'amortissement invalides.")
    base = cost - residual
    quotient, remainder = divmod(base, periods)
    return tuple(quotient + int(index < remainder) for index in range(periods))
