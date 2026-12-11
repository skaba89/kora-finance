"""Capacité commerciale pure, sans mutation ni autorisation RBAC."""

from dataclasses import dataclass

from kora.tenancy.quota_policy import permits_creation


def remaining_capacity(used: int, limit: int | None) -> int | None:
    if type(used) is not int or used < 0:
        raise ValueError("Consommation invalide.")
    if limit is None:
        return None
    if type(limit) is not int or limit < 0:
        raise ValueError("Plafond invalide.")
    return max(0, limit - used)


@dataclass(frozen=True, slots=True, kw_only=True)
class CapacityCheck:
    """Décision pure avant une création sous plafond commercial."""

    used: int
    limit: int | None
    remaining: int | None
    permits_next: bool
    exceeded: bool


def evaluate_capacity(*, used: int, limit: int | None, requested: int = 1) -> CapacityCheck:
    """Combine capacité restante et autorisation de création (sans effet de bord)."""
    remaining = remaining_capacity(used, limit)
    return CapacityCheck(
        used=used,
        limit=limit,
        remaining=remaining,
        permits_next=permits_creation(used=used, limit=limit, requested=requested),
        exceeded=limit is not None and used > limit,
    )
