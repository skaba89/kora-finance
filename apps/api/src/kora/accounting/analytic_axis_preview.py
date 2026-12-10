"""Prévisualisation de ventilations par axe, sans persistance."""

from dataclasses import dataclass

from kora.accounting.analytic_allocation import allocate_amount


@dataclass(frozen=True)
class AxisInput:
    code: str
    weights: tuple[int, ...]


@dataclass(frozen=True)
class AxisPreview:
    code: str
    amounts: tuple[int, ...]


def preview_axes(amount: int, axes: tuple[AxisInput, ...]) -> tuple[AxisPreview, ...]:
    """Chaque axe réconcilie le même montant ; les axes ne sont pas cumulables."""
    if not axes or len(axes) > 20:
        raise ValueError("Nombre d'axes invalide.")
    seen: set[str] = set()
    result: list[AxisPreview] = []
    for axis in axes:
        code = axis.code.strip()
        if not code or code in seen:
            raise ValueError("Code d'axe vide ou dupliqué.")
        seen.add(code)
        result.append(AxisPreview(code, allocate_amount(amount, axis.weights)))
    return tuple(result)
