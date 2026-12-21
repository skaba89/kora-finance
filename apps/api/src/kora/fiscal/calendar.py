"""Calendrier fiscal préparatoire — échéances uniquement lorsqu'elles sont sourcées.

Aucune date n'est inventée. Si une obligation est connue sans délai documenté dans
le registre, elle apparaît avec `due_date=None` et `deadline_sourced=False`.
Ce module ne déclare rien, ne calcule aucun montant et n'écrit rien en base.
"""

from __future__ import annotations

import calendar as pycalendar
from dataclasses import dataclass
from datetime import date

from kora.fiscal.rules import CGI_URL, RULES, FiscalRule, rule_at

# Seul délai de versement explicitement relevé dans le registre (RTS, art. 72).
RTS_PAYMENT_DAYS_AFTER_MONTH = 15


@dataclass(frozen=True)
class CalendarObligation:
    """Échéance ou rappel préparatoire pour une période donnée."""

    code: str
    label: str
    period_start: date
    period_end: date
    due_date: date | None
    deadline_sourced: bool
    rule_codes: tuple[str, ...]
    legal_basis: str
    source_url: str
    source_article: str
    notes: str
    preparation_only: bool = True


def _month_bounds(year: int, month: int) -> tuple[date, date]:
    if not (1 <= month <= 12):
        raise ValueError("Mois hors plage (1–12).")
    last = pycalendar.monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, last)


def _next_month(year: int, month: int) -> tuple[int, int]:
    return (year + 1, 1) if month == 12 else (year, month + 1)


def _rts_due(period_end: date) -> date:
    """Versement dans les 15 jours du mois suivant (art. 72) — jour calendaire 15."""
    y, m = _next_month(period_end.year, period_end.month)
    return date(y, m, RTS_PAYMENT_DAYS_AFTER_MONTH)


def _rule(code: str, on: date, rules: tuple[FiscalRule, ...]) -> FiscalRule | None:
    try:
        return rule_at(code, on, rules)
    except LookupError:
        return None


def calendar_for_month(
    year: int,
    month: int,
    *,
    rules: tuple[FiscalRule, ...] = RULES,
) -> tuple[CalendarObligation, ...]:
    """Obligations préparatoires pour le mois civil `year`/`month`.

    Inclut :
    - RTS avec échéance sourcée (art. 72) si la règle s'applique sur la période ;
    - rappels sans échéance inventée pour VF / TVA / IMF lorsque la règle s'applique.
    """
    start, end = _month_bounds(year, month)
    # Date de référence = dernier jour de la période (règles en vigueur sur le mois).
    on = end
    items: list[CalendarObligation] = []

    rts = _rule("RTS_BAREME", on, rules)
    if rts is not None:
        src = rts.sources[0]
        items.append(
            CalendarObligation(
                code="RTS_VERSEMENT",
                label="Versement de la retenue sur traitements et salaires (RTS)",
                period_start=start,
                period_end=end,
                due_date=_rts_due(end),
                deadline_sourced=True,
                rule_codes=("RTS_BAREME",),
                legal_basis="CGI art. 72 — versement dans les 15 jours du mois suivant",
                source_url=src.url,
                source_article=src.article,
                notes=(
                    "Échéance dérivée uniquement de l'art. 72 (registre). "
                    "Préparation indicative : aucun dépôt ni écriture."
                ),
            )
        )

    vf = _rule("VF_TAUX", on, rules)
    if vf is not None:
        src = vf.sources[0]
        items.append(
            CalendarObligation(
                code="VF_RAPPEL",
                label="Versement forfaitaire sur les salaires (rappel préparatoire)",
                period_start=start,
                period_end=end,
                due_date=None,
                deadline_sourced=False,
                rule_codes=("VF_TAUX",),
                legal_basis="CGI art. 201 — assiette documentée ; délai de versement non relevé",
                source_url=src.url,
                source_article=src.article,
                notes=(
                    "Aucune date d'échéance n'a été relevée dans les sources consultées. "
                    "Rappel préparatoire uniquement — pas de date inventée."
                ),
            )
        )

    tva = _rule("TVA_TAUX_NORMAL", on, rules)
    if tva is not None:
        src = tva.sources[0]
        items.append(
            CalendarObligation(
                code="TVA_RAPPEL",
                label="TVA — rappel préparatoire (échéance non sourcée)",
                period_start=start,
                period_end=end,
                due_date=None,
                deadline_sourced=False,
                rule_codes=("TVA_TAUX_NORMAL", "TVA_TAUX_ZERO"),
                legal_basis="CGI art. 373 — taux documentés ; calendrier déclaratif non relevé",
                source_url=src.url or CGI_URL,
                source_article=src.article,
                notes=(
                    "Les taux sont versionnés ; le rythme et la date de dépôt de la "
                    "déclaration de TVA n'ont pas été établis dans le registre. "
                    "Aucune échéance n'est proposée."
                ),
            )
        )

    return tuple(items)
