"""Contrôle des périodes d'abonnement (demi-ouverts [début, fin))."""

from collections.abc import Iterable
from datetime import date


def periods_overlap(start: date, end: date, other_start: date, other_end: date) -> bool:
    if start >= end or other_start >= other_end:
        raise ValueError("Période invalide.")
    return start < other_end and other_start < end


def has_overlapping_period(
    start: date, end: date, others: Iterable[tuple[date, date]]
) -> bool:
    """Vrai si [start, end) chevauche au moins une période fournie."""
    return any(
        periods_overlap(start, end, other_start, other_end) for other_start, other_end in others
    )
