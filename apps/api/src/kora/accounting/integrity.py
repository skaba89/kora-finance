"""Contrôle d'intégrité des données comptables d'un exercice (P2-08), en lecture seule.

Les règles d'intégrité sont déjà imposées à l'écriture (contraintes et déclencheurs
PostgreSQL : écritures validées immuables, lettrage équilibré…). Ce contrôle les
**revérifie** sur les données stockées : défense en profondeur contre un défaut de code,
une intervention directe en base ou une restauration incomplète. Il ne corrige rien,
ne crée ni ne valide aucune écriture.

Chaque contrôle est déterministe, reproductible et indique ses sources (lignage) :

- ``balanced_entries`` : écriture validée dont le total débit diffère du total crédit, ou
  de total nul.
- ``line_amounts`` : ligne d'écriture validée négative, ou portant à la fois un débit et
  un crédit, ou ni l'un ni l'autre.
- ``entry_dates`` : écriture validée datée hors des bornes de son exercice.
- ``numbering`` : numéros des écritures validées d'un journal sur l'exercice — trou,
  doublon, numéro manquant, ou compteur du journal inférieur au plus grand numéro.
- ``trial_balance`` : total des débits différent du total des crédits sur l'exercice
  (balance générale déséquilibrée).
- ``lettering`` : lettrage dont les lignes ne se compensent pas exactement.

Les lectures passent par une seule session, fournie par l'appelant sous un instantané
REPEATABLE READ (KF-05) : tous les contrôles décrivent un même état.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum

from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from kora.models.integrity import IntegrityRun, IntegrityRunOrigin
from kora.models.ledger import (
    EntryStatus,
    Journal,
    JournalEntry,
    JournalLine,
    JournalSequence,
    Lettering,
    LetteringLine,
)
from kora.models.organization import FiscalYear, FiscalYearStatus

# Éléments cités par contrôle (le nombre total d'anomalies reste exact).
MAX_SAMPLES = 20


class Check(StrEnum):
    BALANCED_ENTRIES = "balanced_entries"
    LINE_AMOUNTS = "line_amounts"
    ENTRY_DATES = "entry_dates"
    NUMBERING = "numbering"
    TRIAL_BALANCE = "trial_balance"
    LETTERING = "lettering"


# Lignage : tables lues par chaque contrôle.
SOURCES: dict[Check, tuple[str, ...]] = {
    Check.BALANCED_ENTRIES: ("journal_entries", "journal_lines"),
    Check.LINE_AMOUNTS: ("journal_entries", "journal_lines"),
    Check.ENTRY_DATES: ("journal_entries", "fiscal_years"),
    Check.NUMBERING: ("journal_entries", "journals", "journal_sequences"),
    Check.TRIAL_BALANCE: ("journal_entries", "journal_lines"),
    Check.LETTERING: ("letterings", "lettering_lines", "journal_lines"),
}


@dataclass(frozen=True)
class Sample:
    """Élément en anomalie : une écriture, un journal ou un lettrage, et le détail constaté."""

    id: uuid.UUID
    detail: str


@dataclass
class CheckResult:
    check: Check
    # Nombre d'anomalies (écritures, lignes, journaux ou lettrages selon le contrôle).
    count: int
    samples: list[Sample] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.count == 0

    @property
    def sources(self) -> tuple[str, ...]:
        return SOURCES[self.check]


def check_integrity(
    session: Session, company_id: uuid.UUID, fiscal_year: FiscalYear
) -> list[CheckResult]:
    """Tous les contrôles, dans l'ordre de ``Check`` (y compris ceux sans anomalie)."""
    return [
        _balanced_entries(session, company_id, fiscal_year),
        _line_amounts(session, company_id, fiscal_year),
        _entry_dates(session, company_id, fiscal_year),
        _numbering(session, company_id, fiscal_year),
        _trial_balance(session, company_id, fiscal_year),
        _lettering(session, company_id, fiscal_year),
    ]


def _posted(company_id: uuid.UUID, fiscal_year: FiscalYear) -> ColumnElement[bool]:
    return and_(
        JournalEntry.tenant_id == company_id,
        JournalEntry.fiscal_year_id == fiscal_year.id,
        JournalEntry.status == EntryStatus.POSTED.value,
    )


def _balanced_entries(
    session: Session, company_id: uuid.UUID, fiscal_year: FiscalYear
) -> CheckResult:
    debit = func.coalesce(func.sum(JournalLine.debit), 0)
    credit = func.coalesce(func.sum(JournalLine.credit), 0)
    rows = session.execute(
        select(JournalEntry.id, debit, credit)
        .outerjoin(JournalLine, JournalLine.entry_id == JournalEntry.id)
        .where(_posted(company_id, fiscal_year))
        .group_by(JournalEntry.id)
        .having(or_(debit != credit, debit == 0))
        .order_by(JournalEntry.entry_date, JournalEntry.id)
    ).all()
    return CheckResult(
        Check.BALANCED_ENTRIES,
        len(rows),
        [Sample(r[0], f"débit {r[1]}, crédit {r[2]}") for r in rows[:MAX_SAMPLES]],
    )


def _line_amounts(session: Session, company_id: uuid.UUID, fiscal_year: FiscalYear) -> CheckResult:
    invalid = or_(
        JournalLine.debit < 0,
        JournalLine.credit < 0,
        and_(JournalLine.debit > 0, JournalLine.credit > 0),
        and_(JournalLine.debit == 0, JournalLine.credit == 0),
    )
    rows = session.execute(
        select(JournalLine.entry_id, JournalLine.line_no, JournalLine.debit, JournalLine.credit)
        .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
        .where(_posted(company_id, fiscal_year), invalid)
        .order_by(JournalLine.entry_id, JournalLine.line_no)
    ).all()
    return CheckResult(
        Check.LINE_AMOUNTS,
        len(rows),
        [Sample(r[0], f"ligne {r[1]} : débit {r[2]}, crédit {r[3]}") for r in rows[:MAX_SAMPLES]],
    )


def _entry_dates(session: Session, company_id: uuid.UUID, fiscal_year: FiscalYear) -> CheckResult:
    rows = session.execute(
        select(JournalEntry.id, JournalEntry.entry_date)
        .where(
            _posted(company_id, fiscal_year),
            or_(
                JournalEntry.entry_date < fiscal_year.start_date,
                JournalEntry.entry_date > fiscal_year.end_date,
            ),
        )
        .order_by(JournalEntry.entry_date, JournalEntry.id)
    ).all()
    return CheckResult(
        Check.ENTRY_DATES,
        len(rows),
        [
            Sample(
                r[0],
                f"datée du {r[1].isoformat()}, exercice du {fiscal_year.start_date.isoformat()}"
                f" au {fiscal_year.end_date.isoformat()}",
            )
            for r in rows[:MAX_SAMPLES]
        ],
    )


def _numbering(session: Session, company_id: uuid.UUID, fiscal_year: FiscalYear) -> CheckResult:
    """Par journal : les numéros des écritures validées forment exactement 1..n, et le
    compteur du journal n'est pas en retard sur le plus grand numéro attribué."""
    rows = session.execute(
        select(
            Journal.id,
            Journal.code,
            func.count(JournalEntry.id),
            func.count(JournalEntry.number),
            func.count(func.distinct(JournalEntry.number)),
            func.min(JournalEntry.number),
            func.max(JournalEntry.number),
        )
        .join(JournalEntry, JournalEntry.journal_id == Journal.id)
        .where(_posted(company_id, fiscal_year))
        .group_by(Journal.id, Journal.code)
        .order_by(Journal.code)
    ).all()
    counters = dict(
        session.execute(
            select(JournalSequence.journal_id, JournalSequence.last_number).where(
                JournalSequence.tenant_id == company_id,
                JournalSequence.fiscal_year_id == fiscal_year.id,
            )
        ).all()
    )
    samples: list[Sample] = []
    count = 0
    for journal_id, code, entries, numbered, distinct, lowest, highest in rows:
        problems: list[str] = []
        if numbered < entries:
            problems.append(f"{entries - numbered} écriture(s) validée(s) sans numéro")
        if distinct < numbered:
            problems.append(f"{numbered - distinct} numéro(s) en double")
        if highest is not None and (lowest != 1 or highest != distinct):
            problems.append(f"numérotation de {lowest} à {highest} pour {distinct} numéro(s)")
        if highest is not None and counters.get(journal_id, 0) < highest:
            problems.append(f"compteur {counters.get(journal_id, 0)} < numéro {highest}")
        if problems:
            count += 1
            if len(samples) < MAX_SAMPLES:
                samples.append(Sample(journal_id, f"journal {code} : " + " ; ".join(problems)))
    return CheckResult(Check.NUMBERING, count, samples)


def _trial_balance(session: Session, company_id: uuid.UUID, fiscal_year: FiscalYear) -> CheckResult:
    debit, credit = session.execute(
        select(
            func.coalesce(func.sum(JournalLine.debit), 0),
            func.coalesce(func.sum(JournalLine.credit), 0),
        )
        .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
        .where(_posted(company_id, fiscal_year))
    ).one()
    if debit == credit:
        return CheckResult(Check.TRIAL_BALANCE, 0)
    return CheckResult(
        Check.TRIAL_BALANCE,
        1,
        [Sample(fiscal_year.id, f"total débit {debit}, total crédit {credit}")],
    )


def _lettering(session: Session, company_id: uuid.UUID, fiscal_year: FiscalYear) -> CheckResult:
    """Lettrages portant au moins une ligne de l'exercice, dont la somme débit moins crédit de
    toutes les lignes (quel que soit leur exercice) n'est pas nulle."""
    in_year = (
        select(LetteringLine.lettering_id)
        .join(JournalLine, JournalLine.id == LetteringLine.line_id)
        .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
        .where(
            LetteringLine.tenant_id == company_id,
            JournalEntry.fiscal_year_id == fiscal_year.id,
        )
    )
    net = func.sum(JournalLine.debit - JournalLine.credit)
    rows = session.execute(
        select(Lettering.id, Lettering.sequence, net)
        .join(LetteringLine, LetteringLine.lettering_id == Lettering.id)
        .join(JournalLine, JournalLine.id == LetteringLine.line_id)
        .where(Lettering.tenant_id == company_id, Lettering.id.in_(in_year))
        .group_by(Lettering.id, Lettering.sequence)
        .having(net != 0)
        .order_by(Lettering.sequence)
    ).all()
    return CheckResult(
        Check.LETTERING,
        len(rows),
        [Sample(r[0], f"lettrage n° {r[1]} : écart {r[2]}") for r in rows[:MAX_SAMPLES]],
    )


# --- Historique (P2-08b) ---------------------------------------------------------------

# Passages conservés et affichés au plus, du plus récent au plus ancien.
HISTORY_LIMIT = 20
# Jour du passage planifié (lundi), comme la revue commentée hebdomadaire.
SCHEDULED_WEEKDAY = 0


def serialize(results: list[CheckResult]) -> list[dict[str, object]]:
    return [
        {
            "check": r.check.value,
            "count": r.count,
            "samples": [{"id": str(s.id), "detail": s.detail} for s in r.samples],
        }
        for r in results
    ]


def record_run(
    session: Session,
    company_id: uuid.UUID,
    fiscal_year: FiscalYear,
    results: list[CheckResult],
    *,
    run_date: date,
    requested_by: uuid.UUID | None,
) -> IntegrityRun | None:
    """Conserve un passage (manuel si `requested_by`, planifié sinon). Un passage planifié
    déjà enregistré ce jour pour cet exercice n'est pas doublé : renvoie None."""
    origin = IntegrityRunOrigin.MANUAL if requested_by else IntegrityRunOrigin.SCHEDULED
    anomalies = sum(r.count for r in results)
    statement = (
        pg_insert(IntegrityRun)
        .values(
            tenant_id=company_id,
            fiscal_year_id=fiscal_year.id,
            origin=origin,
            run_date=run_date,
            requested_by_user_id=requested_by,
            ok=anomalies == 0,
            anomaly_count=anomalies,
            results=serialize(results),
        )
        .on_conflict_do_nothing(
            index_elements=["tenant_id", "fiscal_year_id", "run_date"],
            index_where=IntegrityRun.origin == IntegrityRunOrigin.SCHEDULED,
        )
        .returning(IntegrityRun.id)
    )
    run_id = session.execute(statement).scalar_one_or_none()
    return None if run_id is None else session.get_one(IntegrityRun, run_id)


def history(
    session: Session, company_id: uuid.UUID, fiscal_year_id: uuid.UUID
) -> list[IntegrityRun]:
    return list(
        session.scalars(
            select(IntegrityRun)
            .where(
                IntegrityRun.tenant_id == company_id,
                IntegrityRun.fiscal_year_id == fiscal_year_id,
            )
            .order_by(IntegrityRun.created_at.desc(), IntegrityRun.id)
            .limit(HISTORY_LIMIT)
        )
    )


def scheduled_years(session: Session, company_id: uuid.UUID, today: date) -> list[FiscalYear]:
    """Exercices ouverts et commencés : ceux qu'un passage planifié contrôle."""
    return list(
        session.scalars(
            select(FiscalYear)
            .where(
                FiscalYear.tenant_id == company_id,
                FiscalYear.status == FiscalYearStatus.OPEN.value,
                FiscalYear.start_date <= today,
            )
            .order_by(FiscalYear.start_date)
        )
    )
