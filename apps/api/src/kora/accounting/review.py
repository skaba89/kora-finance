"""Revue automatique d'un dossier (L5a) : contrôles déterministes, en lecture seule.

Aucun modèle de langage ni apprentissage : chaque constat découle d'une règle écrite
ici, reproductible et expliquée à l'écran. Ce sont des **points à vérifier**, jamais des
corrections : rien n'est modifié, aucune écriture n'est créée ni validée.

Règles (indicatives, à valider par un expert-comptable guinéen) :

- ``duplicate_entries`` : écritures validées probablement saisies deux fois — même
  journal, même montant, et même date et même libellé, ou même référence. Les écritures
  contre-passées et les contre-passations sont écartées (l'erreur est déjà corrigée).
- ``cash_credit_balance`` : compte de caisse (57) créditeur à la date de fin — une caisse
  ne peut pas contenir moins que rien.
- ``supplier_debit_balance`` / ``customer_credit_balance`` : fournisseur (40, hors 409
  avances) débiteur, client (41, hors 419 avances reçues) créditeur — souvent un règlement
  mal imputé, parfois une avance légitime.
- ``old_drafts`` : brouillons datés de plus de ``DRAFT_AGE_DAYS`` jours avant la fin de la
  période, jamais validés.
- ``missing_attachment`` : écritures validées sans pièce justificative (hors à-nouveaux
  et écritures de clôture).
- ``unusual_amount`` : écriture dont le montant dépasse ``OUTLIER_FACTOR`` fois la médiane
  de son journal sur la période (journaux d'au moins ``OUTLIER_MIN_ENTRIES`` écritures).

Pas de règle « compte d'attente » : le plan SYSCOHADA révisé chargé n'en désigne aucun
(471 y est « Débiteurs et créditeurs divers ») ; à définir avec l'expert-comptable.

Toutes les lectures passent par une seule session : l'appelant la fournit sous un
instantané REPEATABLE READ (KF-05), pour que les constats décrivent un même état.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    ColumnElement,
    Select,
    Subquery,
    and_,
    case,
    exists,
    func,
    literal,
    or_,
    select,
)
from sqlalchemy.orm import Session, aliased

from kora.accounting.reports import AccountFilter, Period, trial_balance
from kora.models.attachments import Attachment
from kora.models.ledger import (
    EntryOrigin,
    EntryStatus,
    Journal,
    JournalEntry,
    JournalKind,
    JournalLine,
)

# Réglages indicatifs, documentés dans l'écran ; à ajuster après revue d'un expert.
DRAFT_AGE_DAYS = 30
OUTLIER_FACTOR = 10
OUTLIER_MIN_ENTRIES = 20
# Écritures ou comptes cités par constat (le compte total reste exact).
MAX_ITEMS = 20


class Severity(StrEnum):
    IMPORTANT = "important"
    ATTENTION = "attention"
    INFO = "info"


class Rule(StrEnum):
    DUPLICATE_ENTRIES = "duplicate_entries"
    CASH_CREDIT_BALANCE = "cash_credit_balance"
    SUPPLIER_DEBIT_BALANCE = "supplier_debit_balance"
    CUSTOMER_CREDIT_BALANCE = "customer_credit_balance"
    OLD_DRAFTS = "old_drafts"
    MISSING_ATTACHMENT = "missing_attachment"
    UNUSUAL_AMOUNT = "unusual_amount"


SEVERITIES: dict[Rule, Severity] = {
    Rule.DUPLICATE_ENTRIES: Severity.ATTENTION,
    Rule.CASH_CREDIT_BALANCE: Severity.IMPORTANT,
    Rule.SUPPLIER_DEBIT_BALANCE: Severity.INFO,
    Rule.CUSTOMER_CREDIT_BALANCE: Severity.INFO,
    Rule.OLD_DRAFTS: Severity.INFO,
    Rule.MISSING_ATTACHMENT: Severity.INFO,
    Rule.UNUSUAL_AMOUNT: Severity.INFO,
}

_ORDER = {Severity.IMPORTANT: 0, Severity.ATTENTION: 1, Severity.INFO: 2}


@dataclass(frozen=True)
class EntryRef:
    id: uuid.UUID
    entry_date: date
    journal_code: str
    number: int | None
    reference: str | None
    label: str
    amount: int
    status: str
    # Constats groupés (doublons) : écritures d'un même groupe partagent ce numéro.
    group: int | None = None


@dataclass(frozen=True)
class AccountRef:
    id: uuid.UUID
    number: str
    label: str
    # Solde signé à la date de fin : positif = débiteur.
    balance: int


@dataclass
class Finding:
    rule: Rule
    count: int
    entries: list[EntryRef] = field(default_factory=list)
    accounts: list[AccountRef] = field(default_factory=list)

    @property
    def severity(self) -> Severity:
        return SEVERITIES[self.rule]


def review(session: Session, company_id: uuid.UUID, period: Period) -> list[Finding]:
    """Constats de la période, du plus grave au moins grave. Règle sans constat : absente."""
    findings = [
        _duplicates(session, company_id, period),
        *_balances(session, company_id, period),
        _old_drafts(session, company_id, period),
        _missing_attachments(session, company_id, period),
        _unusual_amounts(session, company_id, period),
    ]
    kept = [f for f in findings if f is not None and f.count > 0]
    return sorted(kept, key=lambda f: (_ORDER[f.severity], list(Rule).index(f.rule)))


# --- Écritures


def _totals() -> Subquery:
    """Montant de chaque écriture : somme des débits (égale à celle des crédits)."""
    return (
        select(JournalLine.entry_id, func.sum(JournalLine.debit).label("amount"))
        .group_by(JournalLine.entry_id)
        .subquery()
    )


def _in_period(company_id: uuid.UUID, period: Period) -> ColumnElement[bool]:
    return and_(
        JournalEntry.tenant_id == company_id,
        JournalEntry.fiscal_year_id == period.fiscal_year.id,
        JournalEntry.entry_date >= period.date_from,
        JournalEntry.entry_date <= period.date_to,
    )


def _posted_regular(company_id: uuid.UUID, period: Period) -> ColumnElement[bool]:
    """Écritures validées ordinaires : ni à-nouveaux ni clôture."""
    return and_(
        _in_period(company_id, period),
        JournalEntry.status == EntryStatus.POSTED,
        JournalEntry.origin == EntryOrigin.MANUAL,
        Journal.kind != JournalKind.A_NOUVEAUX,
    )


def _entry_refs(
    session: Session, query: Select[*tuple[Any, ...]], groups: dict[uuid.UUID, int] | None = None
) -> list[EntryRef]:
    return [
        EntryRef(
            id=row.id,
            entry_date=row.entry_date,
            journal_code=row.code,
            number=row.number,
            reference=row.reference,
            label=row.label,
            amount=int(row.amount or 0),
            status=row.status,
            group=(groups or {}).get(row.id),
        )
        for row in session.execute(query)
    ]


def _entry_columns(totals: Subquery, *, outer: bool = False) -> Select[*tuple[Any, ...]]:
    query = select(
        JournalEntry.id,
        JournalEntry.entry_date,
        Journal.code,
        JournalEntry.number,
        JournalEntry.reference,
        JournalEntry.label,
        func.coalesce(totals.c.amount, literal(0)).label("amount"),
        JournalEntry.status,
    ).join(Journal, Journal.id == JournalEntry.journal_id)
    # Un brouillon peut n'avoir aucune ligne : jointure externe pour lui.
    return query.join(totals, totals.c.entry_id == JournalEntry.id, isouter=outer)


def _duplicates(session: Session, company_id: uuid.UUID, period: Period) -> Finding:
    totals = _totals()
    reversal = aliased(JournalEntry)
    reversed_or_reversal = or_(
        JournalEntry.reversal_of_id.is_not(None),
        exists().where(reversal.reversal_of_id == JournalEntry.id),
    )
    base = (
        select(
            JournalEntry.id,
            JournalEntry.journal_id,
            JournalEntry.entry_date,
            JournalEntry.reference,
            func.lower(func.trim(JournalEntry.label)).label("label_key"),
            totals.c.amount,
        )
        .join(Journal, Journal.id == JournalEntry.journal_id)
        .join(totals, totals.c.entry_id == JournalEntry.id)
        .where(_posted_regular(company_id, period), ~reversed_or_reversal)
    ).subquery()
    same_day = func.count().over(
        partition_by=(base.c.journal_id, base.c.amount, base.c.entry_date, base.c.label_key)
    )
    same_ref = func.count().over(partition_by=(base.c.journal_id, base.c.amount, base.c.reference))
    group_day = func.dense_rank().over(
        order_by=(base.c.journal_id, base.c.amount, base.c.entry_date, base.c.label_key)
    )
    group_ref = func.dense_rank().over(
        order_by=(base.c.journal_id, base.c.amount, base.c.reference)
    )
    flagged = select(
        base.c.id,
        same_day.label("same_day"),
        # Référence absente : jamais un doublon par référence.
        case((base.c.reference.is_not(None), same_ref), else_=0).label("same_ref"),
        group_day.label("group_day"),
        group_ref.label("group_ref"),
    ).subquery()
    rows = session.execute(
        select(flagged.c.id, flagged.c.same_day, flagged.c.group_day, flagged.c.group_ref).where(
            or_(flagged.c.same_day > 1, flagged.c.same_ref > 1)
        )
    ).all()
    if not rows:
        return Finding(Rule.DUPLICATE_ENTRIES, 0)
    # Numéro de groupe lisible (1, 2, …) : date et libellé identiques d'abord, sinon référence.
    keys = {
        row.id: (("j", row.group_day) if row.same_day > 1 else ("r", row.group_ref)) for row in rows
    }
    numbering: dict[tuple[str, int], int] = {}
    for key in sorted(set(keys.values())):
        numbering[key] = len(numbering) + 1
    groups = {entry_id: numbering[key] for entry_id, key in keys.items()}
    query = (
        _entry_columns(totals)
        .where(JournalEntry.id.in_(list(groups)))
        .order_by(JournalEntry.entry_date, JournalEntry.id)
    )
    refs = sorted(
        _entry_refs(session, query, groups), key=lambda r: (r.group or 0, r.entry_date, str(r.id))
    )
    return Finding(Rule.DUPLICATE_ENTRIES, len(numbering), entries=refs[:MAX_ITEMS])


def _old_drafts(session: Session, company_id: uuid.UUID, period: Period) -> Finding:
    totals = _totals()
    limit = period.date_to - timedelta(days=DRAFT_AGE_DAYS)
    condition = and_(
        JournalEntry.tenant_id == company_id,
        JournalEntry.fiscal_year_id == period.fiscal_year.id,
        JournalEntry.status == EntryStatus.DRAFT,
        JournalEntry.entry_date >= period.date_from,
        JournalEntry.entry_date <= limit,
    )
    count = session.scalar(select(func.count()).select_from(JournalEntry).where(condition)) or 0
    if count == 0:
        return Finding(Rule.OLD_DRAFTS, 0)
    query = (
        _entry_columns(totals, outer=True)
        .where(condition)
        .order_by(JournalEntry.entry_date, JournalEntry.id)
        .limit(MAX_ITEMS)
    )
    return Finding(Rule.OLD_DRAFTS, count, entries=_entry_refs(session, query))


def _missing_attachments(session: Session, company_id: uuid.UUID, period: Period) -> Finding:
    totals = _totals()
    without = ~exists().where(
        Attachment.tenant_id == company_id, Attachment.entry_id == JournalEntry.id
    )
    condition = and_(_posted_regular(company_id, period), without)
    count = (
        session.scalar(
            select(func.count())
            .select_from(JournalEntry)
            .join(Journal, Journal.id == JournalEntry.journal_id)
            .where(condition)
        )
        or 0
    )
    if count == 0:
        return Finding(Rule.MISSING_ATTACHMENT, 0)
    # Les plus gros montants d'abord : ce sont ceux qu'un contrôle demandera.
    query = (
        _entry_columns(totals)
        .where(condition)
        .order_by(totals.c.amount.desc(), JournalEntry.entry_date, JournalEntry.id)
        .limit(MAX_ITEMS)
    )
    return Finding(Rule.MISSING_ATTACHMENT, count, entries=_entry_refs(session, query))


def _unusual_amounts(session: Session, company_id: uuid.UUID, period: Period) -> Finding:
    totals = _totals()
    stats = (
        select(
            JournalEntry.journal_id,
            func.percentile_cont(0.5).within_group(totals.c.amount).label("median"),
            func.count().label("n"),
        )
        .join(Journal, Journal.id == JournalEntry.journal_id)
        .join(totals, totals.c.entry_id == JournalEntry.id)
        .where(_posted_regular(company_id, period))
        .group_by(JournalEntry.journal_id)
        .having(func.count() >= OUTLIER_MIN_ENTRIES)
        .subquery()
    )
    condition = and_(
        _posted_regular(company_id, period),
        totals.c.amount > stats.c.median * OUTLIER_FACTOR,
    )
    joined = _entry_columns(totals).join(stats, stats.c.journal_id == JournalEntry.journal_id)
    count = (
        session.scalar(select(func.count()).select_from(joined.where(condition).subquery())) or 0
    )
    if count == 0:
        return Finding(Rule.UNUSUAL_AMOUNT, 0)
    query = (
        joined.where(condition).order_by(totals.c.amount.desc(), JournalEntry.id).limit(MAX_ITEMS)
    )
    return Finding(Rule.UNUSUAL_AMOUNT, count, entries=_entry_refs(session, query))


# --- Soldes de comptes


def _balances(session: Session, company_id: uuid.UUID, period: Period) -> list[Finding]:
    """Soldes à la date de fin, depuis le début de l'exercice (à-nouveaux compris)."""
    whole = Period(period.fiscal_year, period.fiscal_year.start_date, period.date_to)
    rows = trial_balance(session, company_id, whole, AccountFilter())
    rules: list[tuple[Rule, Callable[[str, int], bool]]] = [
        (Rule.CASH_CREDIT_BALANCE, lambda n, b: n.startswith("57") and b < 0),
        (
            Rule.SUPPLIER_DEBIT_BALANCE,
            lambda n, b: n.startswith("40") and not n.startswith("409") and b > 0,
        ),
        (
            Rule.CUSTOMER_CREDIT_BALANCE,
            lambda n, b: n.startswith("41") and not n.startswith("419") and b < 0,
        ),
    ]
    findings = []
    for rule, matches in rules:
        hits = [
            AccountRef(id=r.account_id, number=r.number, label=r.label, balance=r.closing)
            for r in rows
            if matches(r.number, r.closing)
        ]
        hits.sort(key=lambda a: (-abs(a.balance), a.number))
        findings.append(Finding(rule, len(hits), accounts=hits[:MAX_ITEMS]))
    return findings


__all__ = [
    "DRAFT_AGE_DAYS",
    "MAX_ITEMS",
    "OUTLIER_FACTOR",
    "OUTLIER_MIN_ENTRIES",
    "AccountRef",
    "EntryRef",
    "Finding",
    "Rule",
    "Severity",
    "review",
]
