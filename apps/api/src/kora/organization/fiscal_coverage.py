"""Couverture de la date du jour par les exercices d'un dossier (alerte de fin d'exercice).

Sans exercice couvrant la date du jour, aucune pièce datée d'aujourd'hui ne peut être
enregistrée (cas réel du 1er janvier 2027 : seul l'exercice 2026 existait). Kora signale :

- `ending` : l'exercice en cours se termine dans `ENDING_SOON_DAYS` jours au plus et aucun
  exercice ne lui fait suite ;
- `uncovered` : aucun exercice ne couvre la date du jour.

Il propose l'exercice suivant : il commence le lendemain de la fin du dernier exercice
(continuité) et dure 12 mois (règle générale OHADA), sans nouvelle règle métier ; la
création passe par le service existant (`create_fiscal_year` : chevauchement, durée
maximale, audit). Rien n'est créé ni clôturé automatiquement.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

# Bandeau orange à partir de 45 jours avant la fin : assez tôt pour une décision du
# dirigeant ou de l'expert-comptable, sans alerte permanente le reste de l'année.
ENDING_SOON_DAYS = 45
# Rappel par e-mail, une seule fois par exercice, 30 jours avant la fin.
REMINDER_DAYS = 30
PROPOSED_MONTHS = 12

Level = Literal["ok", "ending", "uncovered"]


@dataclass(frozen=True, slots=True)
class Period:
    start: date
    end: date  # inclus


@dataclass(frozen=True, slots=True)
class Coverage:
    today: date
    current: Period | None
    days_left: int | None  # jours restants jusqu'à la fin incluse (0 = dernier jour)
    next_exists: bool
    proposed: Period
    level: Level


def _add_months(day: date, months: int) -> date:
    """Même arithmétique que `organization.service._add_months` (fin de mois bornée)."""
    month_index = day.month - 1 + months
    year, month = day.year + month_index // 12, month_index % 12 + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def propose_after(end: date) -> Period:
    """Exercice de 12 mois commençant le lendemain de `end`."""
    start = end + timedelta(days=1)
    return Period(start=start, end=_add_months(start, PROPOSED_MONTHS) - timedelta(days=1))


def coverage(periods: list[Period], today: date) -> Coverage:
    """État de couverture de `today` ; `periods` dans n'importe quel ordre."""
    ordered = sorted(periods, key=lambda p: p.start)
    current = next((p for p in ordered if p.start <= today <= p.end), None)
    if current is not None:
        next_exists = any(p.start > current.end for p in ordered)
        days_left = (current.end - today).days
        level: Level = "ending" if days_left <= ENDING_SOON_DAYS and not next_exists else "ok"
        last_end = max(p.end for p in ordered)
        return Coverage(
            today=today,
            current=current,
            days_left=days_left,
            next_exists=next_exists,
            proposed=propose_after(last_end),
            level=level,
        )
    before = [p for p in ordered if p.end < today]
    after = [p for p in ordered if p.start > today]
    if before:
        proposed = propose_after(max(p.end for p in before))
    elif after:
        # Dossier dont le premier exercice n'a pas encore commencé : combler à partir
        # d'aujourd'hui (jamais avant, aucune date passée inventée).
        proposed = Period(start=today, end=_add_months(today, PROPOSED_MONTHS) - timedelta(days=1))
    else:
        # Aucun exercice (cas théorique : un dossier naît avec son exercice).
        proposed = Period(start=date(today.year, 1, 1), end=date(today.year, 12, 31))
    if after and proposed.end >= after[0].start:
        # Un exercice futur existe : la proposition s'arrête la veille de son début
        # (aucun chevauchement, contiguïté des deux côtés ; le service refuserait sinon).
        proposed = Period(start=proposed.start, end=after[0].start - timedelta(days=1))
    return Coverage(
        today=today,
        current=None,
        days_left=None,
        next_exists=False,
        proposed=proposed,
        level="uncovered",
    )


def reminder_due(cov: Coverage) -> bool:
    """Rappel e-mail dû : exercice en cours à `REMINDER_DAYS` jours au plus de sa fin,
    sans suite. L'unicité par exercice est garantie en base par l'appelant."""
    return (
        cov.current is not None
        and cov.days_left is not None
        and cov.days_left <= REMINDER_DAYS
        and not cov.next_exists
    )
