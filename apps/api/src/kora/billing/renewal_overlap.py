"""Brique préparatoire isolée, sans mutation des données."""

from datetime import date


def periods_overlap(start: date, end: date, other_start: date, other_end: date) -> bool:
    if start >= end or other_start >= other_end:
        raise ValueError("Période invalide.")
    return start < other_end and other_start < end
