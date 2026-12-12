"""Correspondance d'un fichier source vers le format d'import interne. Fonctions pures.

La sortie (`MappingOutcome.content`) est un CSV contrôlé puis confirmé par le circuit
d'import **existant** : ce module ne crée ni écriture, ni compte, ni journal. Toute ligne
qu'il ne sait pas traduire exactement devient une anomalie (numéro de ligne et code,
jamais le contenu) ; rien n'est complété, arrondi ou écarté en silence — les lignes que
l'utilisateur choisit d'ignorer sont comptées avec leurs montants.
"""

import csv
from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from io import StringIO
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from kora.accounting.import_source import (
    MAX_HEADER_LENGTH,
    MAX_SHEETS,
    MAX_SOURCE_COLUMNS,
    Cell,
    DateFormat,
    DecimalSeparator,
    Delimiter,
    Encoding,
    Kind,
    ReadOptions,
    SourceError,
    SourceRow,
    SourceTable,
    ThousandsSeparator,
    cell_text,
    looks_like_formula,
    parse_amount,
    parse_date,
)
from kora.accounting.import_source import Field as SourceField
from kora.accounting.import_validation import MAPPED_COLUMNS, ImportIssue

MAX_ACCOUNT_VALUES = 5000
MAX_JOURNAL_VALUES = 200
MAX_SOURCE_VALUE = 60
CONFIG_VERSION = 1


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ReadConfig(_Strict):
    """Lecture du fichier : toujours explicite une fois l'étape « fichier » confirmée."""

    encoding: Encoding | None = None
    delimiter: Delimiter | None = None
    sheet: Annotated[int, Field(ge=0, lt=MAX_SHEETS)] = 0
    header_row: Annotated[int, Field(ge=1, le=200_000)]

    def options(self) -> ReadOptions:
        return ReadOptions(self.encoding, self.delimiter, self.sheet, self.header_row)


class ColumnRef(_Strict):
    """Colonne désignée par sa position **et** son en-tête : un profil appliqué à un
    fichier dont les colonnes ont bougé est refusé au lieu de lire la mauvaise colonne."""

    index: Annotated[int, Field(ge=0, lt=MAX_SOURCE_COLUMNS)]
    header: Annotated[str, Field(max_length=MAX_HEADER_LENGTH)]


SourceValue = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_SOURCE_VALUE)
]
Sense = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]


class MappingConfig(_Strict):
    """Réglages d'une correspondance. `version` est celle de ce schéma."""

    version: Literal[1] = 1
    kind: Kind
    read: ReadConfig
    columns: dict[SourceField, ColumnRef]
    fixed_journal: Annotated[str, Field(pattern=r"^[A-Z0-9]{1,8}$")] | None = None
    entry_key: Literal["journal_piece", "journal_piece_date"] = "journal_piece"
    date_format: DateFormat | None = None
    amount_mode: Literal["debit_credit", "signed", "amount_direction"]
    positive_is: Literal["debit", "credit"] = "debit"
    debit_values: Annotated[list[Sense], Field(max_length=10)] = []
    credit_values: Annotated[list[Sense], Field(max_length=10)] = []
    decimal_separator: DecimalSeparator
    thousands_separator: ThousandsSeparator
    ignore_zero_rows: bool = False
    ignore_rows_without_account: bool = False
    aggregate_accounts: bool = False
    accounts: Annotated[
        dict[SourceValue, Annotated[str, Field(pattern=r"^[0-9]{1,12}$")]],
        Field(max_length=MAX_ACCOUNT_VALUES),
    ] = {}
    journals: Annotated[
        dict[SourceValue, Annotated[str, Field(pattern=r"^[A-Z0-9]{1,8}$")]],
        Field(max_length=MAX_JOURNAL_VALUES),
    ] = {}

    @model_validator(mode="after")
    def _coherent(self) -> Self:
        columns = set(self.columns)
        amounts: set[SourceField] = {
            "debit_credit": {"debit", "credit"},
            "signed": {"amount"},
            "amount_direction": {"amount", "direction"},
        }[self.amount_mode]  # type: ignore[assignment]
        required: set[SourceField] = {"account", *amounts}
        optional: set[SourceField] = set()
        if self.kind == "journal":
            required |= {"entry", "date", "label"}
            if self.fixed_journal is None:
                required.add("journal")
            if self.aggregate_accounts:
                raise ValueError("Le regroupement par compte est réservé à une balance.")
        else:
            optional = {"label"}
            if self.fixed_journal is not None:
                raise ValueError("Le journal d'une balance d'ouverture se choisit à part.")
        if missing := required - columns:
            raise ValueError("Colonnes à désigner : " + ", ".join(sorted(missing)) + ".")
        if extra := columns - required - optional:
            raise ValueError("Colonnes sans objet : " + ", ".join(sorted(extra)) + ".")
        exact = [self.columns[name].index for name in (*amounts, "account")]
        if len(set(exact)) != len(exact):
            raise ValueError("Une même colonne ne peut pas porter deux montants ou le compte.")
        if "date" in required and self.date_format is None:
            raise ValueError("Choisissez le format de date du fichier.")
        if self.decimal_separator != "none" and self.decimal_separator == self.thousands_separator:
            raise ValueError("Les séparateurs de décimales et de milliers doivent différer.")
        if self.amount_mode == "amount_direction":
            debit = {value.casefold() for value in self.debit_values}
            credit = {value.casefold() for value in self.credit_values}
            if not debit or not credit or debit & credit:
                raise ValueError("Indiquez des valeurs distinctes pour le débit et le crédit.")
        return self


@dataclass(frozen=True)
class Targets:
    """Référentiel du dossier : journaux actifs et comptes actifs imputables."""

    journals: Mapping[str, str]  # code → nature
    accounts: frozenset[str]


@dataclass(frozen=True)
class OpeningSpec:
    journal: str
    day: date
    label: str

    @property
    def reference(self) -> str:
        return f"OUVERTURE {self.day.isoformat()}"


@dataclass(frozen=True)
class ValueMatch:
    """Valeur distincte du fichier (compte ou journal) et son sort."""

    source: str
    rows: int
    target: str | None
    # « exact » : même code dans le dossier ; « mapped » : choisi par l'utilisateur ;
    # « unresolved » : à associer. `suggestion` n'est jamais appliquée d'office.
    status: Literal["exact", "mapped", "unresolved"]
    suggestion: str | None = None


@dataclass(frozen=True)
class MappedLine:
    row: int
    journal: str
    entry: str
    day: date
    account: str
    label: str
    debit: int
    credit: int


@dataclass
class MappingOutcome:
    content: bytes = b""
    lines: list[MappedLine] = field(default_factory=list)
    issues: list[ImportIssue] = field(default_factory=list)
    warnings: list[ImportIssue] = field(default_factory=list)
    accounts: list[ValueMatch] = field(default_factory=list)
    journals: list[ValueMatch] = field(default_factory=list)
    source_rows: int = 0
    blank_rows: int = 0
    rejected_rows: int = 0
    unreadable_amounts: int = 0
    source_debit: int = 0
    source_credit: int = 0
    ignored_rows: int = 0
    ignored_debit: int = 0
    ignored_credit: int = 0
    # Écritures dont au moins une ligne est en anomalie : leur déséquilibre apparent
    # n'est qu'une conséquence, il n'est pas signalé une seconde fois.
    incomplete_entries: set[tuple[str, str]] = field(default_factory=set)

    def first_rows(self) -> dict[int, tuple[str, str]]:
        found: dict[tuple[str, str], int] = {}
        for line in self.lines:
            found.setdefault((line.journal, line.entry), line.row)
        return {row: key for key, row in found.items()}

    def differences(self) -> list[tuple[int, int]]:
        """(première ligne, débit - crédit) de chaque écriture complète déséquilibrée."""
        nets: dict[tuple[str, str], int] = defaultdict(int)
        for line in self.lines:
            nets[line.journal, line.entry] += line.debit - line.credit
        return [
            (row, nets[key])
            for row, key in sorted(self.first_rows().items())
            if nets[key] and key not in self.incomplete_entries
        ]


def suggest_account(source: str, accounts: frozenset[str]) -> str | None:
    """« 57110000 » → 5711 (zéros de remplissage), « 411DUPONT » → 411 (préfixe)."""
    digits = source
    while len(digits) > 1 and digits.endswith("0"):
        digits = digits[:-1]
        if digits in accounts:
            return digits
    for length in range(min(len(source) - 1, 12), 1, -1):
        if source[:length] in accounts:
            return source[:length]
    return None


class _Resolver:
    """Associe chaque valeur distincte une seule fois et compte ses lignes."""

    def __init__(
        self, chosen: Mapping[str, str], known: Mapping[str, str] | frozenset[str], limit: int
    ) -> None:
        self._chosen = chosen
        self._known = known
        self._limit = limit
        self.counts: Counter[str] = Counter()

    def __call__(self, source: str) -> str | None:
        self.counts[source] += 1
        if len(self.counts) > self._limit:
            raise SourceError("too_many_values")
        return self._target(source)

    def _target(self, source: str) -> str | None:
        target = self._chosen.get(source, source)
        return target if target in self._known else None

    def matches(self, suggestions: frozenset[str] | None = None) -> list[ValueMatch]:
        found = []
        for source, rows in sorted(self.counts.items()):
            target = self._target(source)
            status: Literal["exact", "mapped", "unresolved"] = "unresolved"
            if target is not None:
                status = "mapped" if source in self._chosen else "exact"
            suggestion = (
                suggest_account(source, suggestions)
                if target is None and suggestions is not None
                else None
            )
            found.append(ValueMatch(source, rows, target, status, suggestion))
        return found


class _Mapper:
    def __init__(self, config: MappingConfig, targets: Targets, opening: OpeningSpec | None):
        self.config = config
        self.opening = opening
        self.targets = targets
        self.accounts = _Resolver(config.accounts, targets.accounts, MAX_ACCOUNT_VALUES)
        self.journals = _Resolver(config.journals, targets.journals, MAX_JOURNAL_VALUES)
        self.debit_values = {value.casefold() for value in config.debit_values}
        self.credit_values = {value.casefold() for value in config.credit_values}
        self.out = MappingOutcome()

    def _cell(self, row: SourceRow, name: SourceField) -> Cell:
        ref = self.config.columns.get(name)
        if ref is None or ref.index >= len(row.cells):
            return ""
        return row.cells[ref.index]

    def _text(self, row: SourceRow, name: SourceField, codes: list[str]) -> str:
        text = cell_text(self._cell(row, name))
        if looks_like_formula(text):
            codes.append("formula_not_allowed")
        return text

    def _amount(self, row: SourceRow, name: SourceField) -> int:
        config = self.config
        return parse_amount(
            self._cell(row, name), config.decimal_separator, config.thousands_separator
        )

    def _amounts(self, row: SourceRow) -> tuple[int, int]:
        config = self.config
        if config.amount_mode == "debit_credit":
            debit, credit = self._amount(row, "debit"), self._amount(row, "credit")
            if debit < 0 or credit < 0:
                # Contre-passation ou erreur ? Le sens n'est pas retourné d'office.
                raise SourceError("negative_amount")
            return debit, credit
        amount = self._amount(row, "amount")
        if config.amount_mode == "signed":
            if config.positive_is == "credit":
                amount = -amount
            return max(amount, 0), max(-amount, 0)
        if amount < 0:
            raise SourceError("negative_amount")
        sense = cell_text(self._cell(row, "direction")).casefold()
        if sense in self.debit_values:
            return amount, 0
        if sense in self.credit_values:
            return 0, amount
        if amount == 0 and not sense:
            return 0, 0
        raise SourceError("unknown_direction")

    def _ignored(self, debit: int, credit: int) -> None:
        self.out.ignored_rows += 1
        self.out.ignored_debit += debit
        self.out.ignored_credit += credit

    def row(self, row: SourceRow, width: int) -> None:
        out, config = self.out, self.config
        if any(cell_text(cell) for cell in row.cells[width:]):
            # Séparateur non protégé dans un libellé : les colonnes sont décalées.
            out.unreadable_amounts += 1
            self._reject(row, ["column_count"], None)
            return
        codes: list[str] = []
        debit = credit = 0
        try:
            debit, credit = self._amounts(row)
            out.source_debit += debit
            out.source_credit += credit
        except SourceError as exc:
            out.unreadable_amounts += 1
            codes.append(exc.code)
        account_text = self._text(row, "account", codes)
        if not codes:
            if not account_text and config.ignore_rows_without_account:
                self._ignored(debit, credit)
                return
            if debit == 0 and credit == 0:
                if config.ignore_zero_rows:
                    self._ignored(0, 0)
                    return
                codes.append("zero_amount")
            elif debit and credit:
                codes.append("both_sides")
        account = None
        if not account_text:
            codes.append("missing_account")
        elif len(account_text) > MAX_SOURCE_VALUE:
            codes.append("invalid_text")
        else:
            account = self.accounts(account_text)
            if account is None:
                codes.append("unresolved_account")
        label = self._text(row, "label", codes)
        key, day = self._entry(row, codes)
        if codes or account is None or key is None or day is None:
            self._reject(row, codes, key)
            return
        out.lines.append(MappedLine(row.number, *key, day, account, label, debit, credit))

    def _entry(
        self, row: SourceRow, codes: list[str]
    ) -> tuple[tuple[str, str] | None, date | None]:
        if self.opening is not None:
            return (self.opening.journal, self.opening.reference), self.opening.day
        config = self.config
        journal = config.fixed_journal
        if journal is None:
            source = self._text(row, "journal", codes)
            if not source or len(source) > MAX_SOURCE_VALUE:
                codes.append("missing_journal" if not source else "invalid_text")
            else:
                journal = self.journals(source)
                if journal is None:
                    codes.append("unresolved_journal")
        elif journal not in self.targets.journals:
            codes.append("unknown_journal")
        entry = self._text(row, "entry", codes)
        if not entry:
            codes.append("missing_entry")
        day = None
        try:
            assert config.date_format is not None  # noqa: S101 (garanti par MappingConfig)
            day = parse_date(self._cell(row, "date"), config.date_format)
        except SourceError as exc:
            codes.append(exc.code)
        if day is not None and entry and config.entry_key == "journal_piece_date":
            entry = f"{entry} ({day.isoformat()})"
        if journal is None or not entry:
            return None, day
        return (journal, entry), day

    def _reject(self, row: SourceRow, codes: list[str], key: tuple[str, str] | None) -> None:
        self.out.rejected_rows += 1
        self.out.issues.extend(ImportIssue(row.number, code) for code in dict.fromkeys(codes))
        if key is not None:
            self.out.incomplete_entries.add(key)


def _entry_labels(out: MappingOutcome) -> dict[tuple[str, str], str]:
    """Libellé de l'écriture : le premier libellé non vide de ses lignes."""
    labels: dict[tuple[str, str], str] = {}
    for line in out.lines:
        if line.label:
            labels.setdefault((line.journal, line.entry), line.label)
    return labels


def _aggregate(lines: list[MappedLine]) -> list[MappedLine]:
    """Une ligne par compte cible et par sens : débits et crédits ne se compensent pas."""
    totals: dict[tuple[str, bool], int] = defaultdict(int)
    first: dict[tuple[str, bool], MappedLine] = {}
    for line in lines:
        key = (line.account, line.debit > 0)
        totals[key] += line.debit or line.credit
        first.setdefault(key, line)
    return [
        MappedLine(
            line.row,
            line.journal,
            line.entry,
            line.day,
            line.account,
            "",
            totals[key] if key[1] else 0,
            0 if key[1] else totals[key],
        )
        for key, line in first.items()
    ]


def _write(out: MappingOutcome, labels: Mapping[tuple[str, str], str]) -> bytes:
    stream = StringIO(newline="")
    writer = csv.writer(stream, delimiter=";", lineterminator="\n")
    writer.writerow(MAPPED_COLUMNS)
    for line in out.lines:
        label = labels.get((line.journal, line.entry), "")
        writer.writerow(
            (
                line.journal,
                line.entry,
                line.day.isoformat(),
                line.account,
                label,
                line.debit,
                line.credit,
                "" if line.label == label else line.label,
                line.row,
            )
        )
    return stream.getvalue().encode()


def _duplicates(out: MappingOutcome) -> list[ImportIssue]:
    """Doublons internes : signalés, jamais supprimés."""
    warnings: list[ImportIssue] = []
    seen: set[tuple[str, str, str, str, int, int]] = set()
    groups: dict[tuple[str, str], list[MappedLine]] = defaultdict(list)
    for line in out.lines:
        identity = (line.journal, line.entry, line.account, line.label, line.debit, line.credit)
        if identity in seen:
            warnings.append(ImportIssue(line.row, "duplicate_line"))
        seen.add(identity)
        groups[line.journal, line.entry].append(line)
    known: set[tuple[str, date, tuple[tuple[str, int, int], ...]]] = set()
    for (journal, _), lines in groups.items():
        signature = (
            journal,
            lines[0].day,
            tuple(sorted((line.account, line.debit, line.credit) for line in lines)),
        )
        if signature in known:
            warnings.append(ImportIssue(lines[0].row, "duplicate_entry"))
        known.add(signature)
    return warnings


def _opening_warnings(out: MappingOutcome, table: SourceTable, config: MappingConfig) -> None:
    """Points à vérifier par un expert-comptable, jamais corrigés d'office."""
    index = config.columns["account"].index
    sources = {
        row.number: cell_text(row.cells[index]) for row in table.rows if index < len(row.cells)
    }
    seen: set[str] = set()
    for line in out.lines:
        if sources[line.row] in seen:
            out.warnings.append(ImportIssue(line.row, "duplicate_account"))
        seen.add(sources[line.row])
        if line.account[0] not in "12345":
            out.warnings.append(ImportIssue(line.row, "income_account_in_opening"))


def apply_mapping(
    table: SourceTable,
    config: MappingConfig,
    targets: Targets,
    *,
    opening: OpeningSpec | None = None,
) -> MappingOutcome:
    """Traduit la table. `opening` est exigé pour une balance, et pour elle seule."""
    if (config.kind == "opening_balance") != (opening is not None):
        raise ValueError("Paramètres d'ouverture incohérents avec le type d'import.")
    for ref in config.columns.values():
        if ref.index >= len(table.headers) or table.headers[ref.index] != ref.header:
            raise SourceError("header_mismatch", config.read.header_row)
    mapper = _Mapper(config, targets, opening)
    for row in table.rows:
        mapper.row(row, len(table.headers))
    out = mapper.out
    out.source_rows = len(table.rows)
    out.blank_rows = table.blank_rows
    out.accounts = mapper.accounts.matches(targets.accounts)
    out.journals = mapper.journals.matches()
    if opening is not None:
        _opening_warnings(out, table, config)
        if config.aggregate_accounts:
            out.lines = _aggregate(out.lines)
        labels = {(opening.journal, opening.reference): opening.label}
    else:
        out.warnings.extend(_duplicates(out))
        labels = _entry_labels(out)
        unlabelled = {row: key for row, key in out.first_rows().items() if key not in labels}
        out.issues.extend(ImportIssue(row, "missing_label") for row in unlabelled)
        kept = [line for line in out.lines if (line.journal, line.entry) in labels]
        out.rejected_rows += len(out.lines) - len(kept)
        out.lines = kept
    out.content = _write(out, labels)
    return out
