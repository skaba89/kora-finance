"""Ventilation analytique en unités entières, sans mutation du grand livre."""

from collections.abc import Sequence


def allocate_amount(amount: int, weights: Sequence[int]) -> tuple[int, ...]:
    """Plus forts restes, égalités départagées par l'ordre fourni."""
    if type(amount) is not int:
        raise ValueError("Montant entier requis.")
    if not weights or any(type(weight) is not int or weight < 0 for weight in weights):
        raise ValueError("Poids invalides.")
    total = sum(weights)
    if total == 0:
        raise ValueError("Somme des poids nulle.")
    shares = [divmod(abs(amount) * weight, total) for weight in weights]
    values = [quotient for quotient, _ in shares]
    remaining = abs(amount) - sum(values)
    order = sorted(range(len(weights)), key=lambda index: (-shares[index][1], index))
    for index in order[:remaining]:
        values[index] += 1
    sign = -1 if amount < 0 else 1
    return tuple(sign * value for value in values)
