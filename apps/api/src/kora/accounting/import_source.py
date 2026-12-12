"""Lecture d'un fichier comptable aux colonnes quelconques (CSV ou XLSX).

Fonctions pures : ni base, ni tenant, ni écriture. Deux usages distincts :
- **proposer** (encodage, séparateur, ligne d'en-tête, colonnes, formats) à partir d'un
  échantillon borné. Une proposition n'est jamais appliquée sans confirmation, et rien
  n'est proposé quand plusieurs lectures sont possibles ;
- **lire** avec des options explicites, sous les mêmes protections que l'import normalisé
  (taille, archive ZIP, XML sans DTD, aucune formule, aucune macro).
"""

import csv
import re
import unicodedata
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO, StringIO
from itertools import islice
from typing import Literal

import openpyxl
from openpyxl.worksheet._read_only import ReadOnlyWorksheet

from kora.accounting.import_business import MAX_CSV_BYTES
from kora.accounting.import_validation import MAX_IMPORT_ROWS
from kora.accounting.import_xlsx import MAX_XLSX_BYTES, _check_archive, _RejectedError
from kora.accounting.limits import MAX_LINE_AMOUNT

MAX_SOURCE_COLUMNS = 60
MAX_SHEETS = 20
MAX_HEADER_SCAN = 30
SAMPLE_ROWS = 300
MAX_HEADER_LENGTH = 80
_DETECTION_ROWS = 50

Encoding = Literal["utf-8", "cp1252", "cp850", "utf-16"]
Delimiter = Literal[";", ",", "\t", "|"]
DecimalSeparator = Literal["none", ",", "."]
ThousandsSeparator = Literal["none", "space", ".", ",", "'"]
DateFormat = Literal["DD/MM/YYYY", "MM/DD/YYYY", "YYYY-MM-DD", "DD/MM/YY", "YYYYMMDD", "DDMMYYYY"]
Kind = Literal["journal", "opening_balance"]
Field = Literal[
    "journal", "entry", "date", "account", "label", "debit", "credit", "amount", "direction"
]
Cell = str | int | Decimal | date

DELIMITERS: tuple[Delimiter, ...] = (";", "\t", "|", ",")
DATE_FORMATS: dict[DateFormat, tuple[str, tuple[int, int, int]]] = {
    # Motif et position de l'année, du mois et du jour dans les groupes.
    "DD/MM/YYYY": (r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})", (3, 2, 1)),
    "MM/DD/YYYY": (r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})", (3, 1, 2)),
    "YYYY-MM-DD": (r"(\d{4})[/.\-](\d{1,2})[/.\-](\d{1,2})", (1, 2, 3)),
    "DD/MM/YY": (r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2})", (3, 2, 1)),
    "YYYYMMDD": (r"(\d{4})(\d{2})(\d{2})", (1, 2, 3)),
    "DDMMYYYY": (r"(\d{2})(\d{2})(\d{4})", (3, 2, 1)),
}
_TIME = r"(?:[ T]\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?)?"
_SPACES = dict.fromkeys(map(ord, "\u00a0\u202f\u2009\u2007"), " ")

# En-têtes usuels, réduits à leurs lettres et chiffres sans accent. L'ordre est une
# priorité : le premier synonyme présent l'emporte.
_SYNONYMS: dict[Field, tuple[str, ...]] = {
    "journal": (
        "codejournal", "journalcode", "journal", "codejnl", "jnl", "jal", "codejal",
        "journalid", "journaltype",
    ),
    "entry": (
        "numeroecriture", "necriture", "noecriture", "ecriturenum", "numecriture", "ecriture",
        "npiece", "nopiece", "numeropiece", "numpiece", "piece", "pieceref", "refpiece",
        "entryno", "entrynumber", "entryid", "entry", "journalentry", "voucherno",
        "vouchernumber", "voucher", "documentno", "documentnumber", "document", "transactionid",
        "transactionno", "reference", "ref",
    ),
    "date": (
        "dateecriture", "ecrituredate", "datecomptable", "datepiece", "date", "postingdate",
        "entrydate", "accountingdate", "transactiondate", "jour",
    ),
    "account": (
        "numerocompte", "ncompte", "nocompte", "comptenum", "numcompte", "codecompte",
        "comptegeneral", "compte", "accountnumber", "accountno", "accountcode", "glaccount",
        "account",
    ),
    "label": (
        "libelleecriture", "ecriturelib", "libelle", "designation", "intitule",
        "intitulecompte", "intituleducompte", "libellecompte", "libelleducompte", "description",
        "narration", "memo", "label", "accountname", "accountdescription",
    ),
    "debit": ("debit", "montantdebit", "debitamount", "mouvementdebit", "debits"),
    "credit": ("credit", "montantcredit", "creditamount", "mouvementcredit", "credits"),
    "amount": ("montant", "montantsigne", "amount", "solde", "balance", "soldefinal"),
    "direction": ("sens", "debitcredit", "dc", "drcr", "direction", "side"),
}  # fmt: skip
# Balance : le solde prime sur les mouvements de la période.
_BALANCE_SYNONYMS: dict[Field, tuple[str, ...]] = {
    "debit": ("soldedebiteur", "soldesdebiteurs", "soldedebit", "debitbalance", "closingdebit"),
    "credit": (
        "soldecrediteur", "soldescrediteurs", "soldecredit", "creditbalance", "closingcredit",
    ),
    "amount": ("solde", "soldefinal", "balance", "closingbalance"),
}  # fmt: skip


class SourceError(ValueError):
    """Fichier illisible : un code stable et un numéro de ligne, jamais le contenu."""

    def __init__(self, code: str, row: int = 1) -> None:
        super().__init__(code)
        self.code = code
        self.row = row


@dataclass(frozen=True)
class ReadOptions:
    """Options explicites ; `encoding` et `delimiter` sont sans objet pour un classeur."""

    encoding: Encoding | None
    delimiter: Delimiter | None
    sheet: int
    header_row: int


@dataclass(frozen=True)
class SourceRow:
    number: int
    cells: list[Cell]


@dataclass(frozen=True)
class SourceTable:
    headers: list[str]
    rows: list[SourceRow]
    blank_rows: int


# --- Cellules


def cell_text(cell: Cell) -> str:
    if isinstance(cell, str):
        return cell.translate(_SPACES).strip()
    return cell.isoformat() if isinstance(cell, date) else str(cell)


def _excel_cell(value: object) -> Cell:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, float):
        # `repr` restitue l'écriture décimale exacte la plus courte du nombre du classeur :
        # aucune opération n'est faite en flottant, et une décimale non nulle sera refusée.
        number = Decimal(repr(value))
        return int(number) if number == number.to_integral_value() else number
    if isinstance(value, int):
        return value
    return str(value)


def _blank(cells: Iterable[Cell]) -> bool:
    return all(isinstance(cell, str) and not cell.strip() for cell in cells)


def looks_like_formula(text: str) -> bool:
    """Texte qu'un tableur exécuterait à la réouverture d'un export (injection CSV)."""
    if text.startswith(("=", "@")):
        return True
    return text.startswith(("+", "-")) and any(char in text for char in "(|!=")


# --- Montants et dates : formats toujours explicites


def parse_amount(cell: Cell, decimal: DecimalSeparator, thousands: ThousandsSeparator) -> int:
    """Montant GNF entier signé. Une cellule vide vaut zéro ; tout le reste est exact ou
    refusé (`SourceError`) : ni arrondi, ni séparateur deviné."""
    if isinstance(cell, Decimal):
        raise SourceError("fractional_amount")
    if isinstance(cell, date):
        raise SourceError("invalid_amount")
    if isinstance(cell, int):
        return _bounded(cell)
    text = cell_text(cell).replace("\u2212", "-")
    if not text:
        return 0
    integer = r"[0-9]+"
    separator = " " if thousands == "space" else thousands
    if thousands != "none":
        integer = rf"[0-9]{{1,3}}(?:{re.escape(separator)}[0-9]{{3}})+|{integer}"
    fraction = "" if decimal == "none" else rf"(?:{re.escape(decimal)}([0-9]+))?"
    match = re.fullmatch(rf"([+-]?)({integer}){fraction}", text)
    if match is None or len(text) > 40:
        raise SourceError("invalid_amount")
    decimals = (match[3] or "") if decimal != "none" else ""
    if decimals.strip("0"):
        raise SourceError("fractional_amount")
    if len(decimals) == 3 and re.fullmatch(r"[1-9][0-9]{0,2}", match[2]):
        # « 1.000 » : mille ou un ? Trois décimales nulles ne tranchent pas.
        raise SourceError("ambiguous_amount")
    digits = match[2] if thousands == "none" else match[2].replace(separator, "")
    return _bounded(int(match[1] + digits))


def _bounded(value: int) -> int:
    if abs(value) > MAX_LINE_AMOUNT:
        raise SourceError("amount_limit")
    return value


def parse_date(cell: Cell, date_format: DateFormat) -> date:
    """Une vraie date de classeur est sans ambiguïté ; un texte suit le format choisi."""
    if isinstance(cell, date):
        return cell
    pattern, (year, month, day) = DATE_FORMATS[date_format]
    match = re.fullmatch(pattern + _TIME, cell_text(cell), flags=re.ASCII)
    if match is None:
        raise SourceError("invalid_date")
    century = 2000 if date_format == "DD/MM/YY" else 0
    try:
        return date(century + int(match[year]), int(match[month]), int(match[day]))
    except ValueError as exc:
        raise SourceError("invalid_date") from exc


def possible_date_formats(cells: Iterable[Cell]) -> list[DateFormat]:
    """Formats qui lisent *toutes* les valeurs : plusieurs ⇒ l'utilisateur doit trancher.
    De vraies dates de classeur n'ont pas de format : l'ISO, sans ambiguïté, suffit."""
    filled = [cell for cell in cells if cell_text(cell)]
    values = [cell for cell in filled if not isinstance(cell, date)]
    if not values:
        return ["YYYY-MM-DD"] if filled else []
    found: list[DateFormat] = []
    for date_format in DATE_FORMATS:
        try:
            for value in values:
                parse_date(value, date_format)
        except SourceError:
            continue
        found.append(date_format)
    return found


def possible_amount_formats(
    cells: Iterable[Cell],
) -> list[tuple[DecimalSeparator, ThousandsSeparator]]:
    """Couples (décimales, milliers) qui expliquent *tous* les séparateurs présents."""
    values = [text for cell in cells if isinstance(cell, str) and (text := cell_text(cell))]
    present = {char for value in values for char in value if char in " .,'"}
    found: list[tuple[DecimalSeparator, ThousandsSeparator]] = []
    decimals: tuple[DecimalSeparator, ...] = ("none", ",", ".")
    thousands: tuple[ThousandsSeparator, ...] = ("none", "space", ".", ",", "'")
    for decimal in decimals:
        for group in thousands:
            used = {decimal, " " if group == "space" else group} - {"none"}
            if used != present or (decimal == group and decimal != "none"):
                continue
            try:
                for value in values:
                    _readable(value, decimal, group)
            except SourceError:
                continue
            found.append((decimal, group))
    return found


def _readable(value: str, decimal: DecimalSeparator, thousands: ThousandsSeparator) -> None:
    try:
        parse_amount(value, decimal, thousands)
    except SourceError as exc:
        # Une décimale non nulle sera refusée à l'import, mais le format est bien celui-là.
        if exc.code not in ("fractional_amount", "ambiguous_amount", "amount_limit"):
            raise


# --- CSV


def detect_encoding(content: bytes) -> tuple[Encoding, bool]:
    """(encodage proposé, certitude). Un fichier ANSI n'est jamais certain : cp1252 et
    cp850 lisent les mêmes octets différemment."""
    if content.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "utf-16", True
    try:
        content.decode("utf-8-sig")
    except UnicodeError:
        return "cp1252", False
    return "utf-8", True


def _decode(content: bytes, encoding: Encoding) -> str:
    if len(content) > MAX_CSV_BYTES:
        raise SourceError("file_size_limit")
    try:
        text = content.decode("utf-8-sig" if encoding == "utf-8" else encoding)
    except UnicodeError as exc:
        raise SourceError("invalid_encoding") from exc
    if "\x00" in text:
        raise SourceError("invalid_encoding")
    return text


def detect_delimiter(text: str) -> tuple[Delimiter, bool]:
    """Séparateur qui découpe le plus de lignes en un même nombre de colonnes."""
    scores: list[tuple[int, int, Delimiter]] = []
    total = 0
    for delimiter in DELIMITERS:
        widths: Counter[int] = Counter()
        try:
            reader = csv.reader(StringIO(text, newline=""), delimiter=delimiter, strict=True)
            for row in islice(reader, _DETECTION_ROWS):
                if not _blank(row):
                    widths[len(row)] += 1
        except csv.Error:
            continue
        total = max(total, sum(widths.values()))
        usable = [(count, width) for width, count in widths.items() if width >= 2]
        if usable:
            count, width = max(usable)
            scores.append((count, width, delimiter))
    if not scores:
        return ";", False
    scores.sort(key=lambda score: score[:2], reverse=True)
    clear = len(scores) == 1 or scores[0][0] > scores[1][0]
    return scores[0][2], clear and scores[0][0] * 5 >= total * 4


def _csv_rows(text: str, delimiter: Delimiter) -> Iterator[SourceRow]:
    reader = csv.reader(StringIO(text, newline=""), delimiter=delimiter, strict=True)
    while True:
        try:
            row = next(reader, None)
        except csv.Error as exc:
            raise SourceError("invalid_csv", max(reader.line_num, 1)) from exc
        if row is None:
            return
        yield SourceRow(reader.line_num, list(row))


# --- XLSX


def _max_row() -> int:
    return MAX_IMPORT_ROWS + MAX_HEADER_SCAN + 1


def read_workbook(content: bytes, sheet: int) -> tuple[list[str], list[SourceRow]]:
    """(noms des feuilles, lignes de la feuille choisie)."""
    if len(content) > MAX_XLSX_BYTES:
        raise SourceError("file_size_limit")
    try:
        _check_archive(content, max_columns=MAX_SOURCE_COLUMNS, max_row=_max_row())
        workbook = openpyxl.load_workbook(BytesIO(content), read_only=True, data_only=False)
        try:
            names = list(workbook.sheetnames)
            if not 1 <= len(names) <= MAX_SHEETS or len(workbook.worksheets) != len(names):
                raise SourceError("sheet_count")
            if not 0 <= sheet < len(names):
                raise SourceError("unknown_sheet")
            selected = workbook.worksheets[sheet]
            if not isinstance(selected, ReadOnlyWorksheet):
                raise SourceError("invalid_xlsx")
            selected.reset_dimensions()
            rows = [
                SourceRow(number, [_excel_cell(value) for value in values])
                for number, values in enumerate(selected.iter_rows(values_only=True), start=1)
            ]
            return names, rows
        finally:
            workbook.close()
    except SourceError:
        raise
    except _RejectedError as exc:
        raise SourceError(exc.code, exc.row) from exc
    except Exception as exc:
        # Exceptions hétérogènes des analyseurs ZIP/XML/Excel : jamais leur contenu.
        raise SourceError("invalid_xlsx") from exc


# --- Table


def _headers(cells: list[Cell]) -> list[str]:
    headers = [cell_text(cell)[:MAX_HEADER_LENGTH] for cell in cells]
    while headers and not headers[-1]:
        headers.pop()
    if len(headers) > MAX_SOURCE_COLUMNS:
        raise SourceError("too_many_columns")
    return headers


def _table(rows: Iterable[SourceRow], header_row: int) -> SourceTable:
    headers: list[str] | None = None
    data: list[SourceRow] = []
    blank = 0
    for row in rows:
        if row.number < header_row:
            continue
        if headers is None:
            if row.number != header_row:
                break
            headers = _headers(row.cells)
            continue
        if _blank(row.cells):
            blank += 1
            continue
        if len(data) == MAX_IMPORT_ROWS:
            raise SourceError("row_limit", row.number)
        data.append(row)
    if not headers:
        raise SourceError("invalid_header", header_row)
    if not data:
        raise SourceError("empty_import", header_row)
    return SourceTable(headers, data, blank)


def read_table(content: bytes, file_format: str, options: ReadOptions) -> SourceTable:
    if file_format == "raw-xlsx":
        _, rows = read_workbook(content, options.sheet)
        return _table(rows, options.header_row)
    if options.encoding is None or options.delimiter is None:
        raise SourceError("invalid_format_options")
    return _table(
        _csv_rows(_decode(content, options.encoding), options.delimiter), options.header_row
    )


# --- Propositions


def normalize_header(header: str) -> str:
    decomposed = unicodedata.normalize("NFKD", header.casefold())
    return "".join(char for char in decomposed if char.isascii() and char.isalnum())


def propose_columns(headers: list[str], kind: Kind) -> dict[Field, int]:
    """Colonnes reconnues par leur seul nom, sans valeur approchée."""
    names = [normalize_header(header) for header in headers]
    found: dict[Field, int] = {}
    for field, synonyms in _SYNONYMS.items():
        if kind == "opening_balance":
            if field in ("journal", "entry", "date"):
                continue
            synonyms = (*_BALANCE_SYNONYMS.get(field, ()), *synonyms)  # noqa: PLW2901
        for synonym in synonyms:
            if synonym in names:
                found[field] = names.index(synonym)
                break
    return found


def detect_header_row(rows: Iterable[SourceRow]) -> int:
    """Première des lignes qui ressemblent le plus à un en-tête (titres et lignes de
    présentation ignorés) ; à défaut, la première ligne non vide la plus large."""
    best = (0, 0, 0)
    for row in islice((r for r in rows if not _blank(r.cells)), MAX_HEADER_SCAN):
        texts = [cell_text(cell) for cell in row.cells]
        known = len(propose_columns(texts, "journal"))
        filled = sum(1 for cell in row.cells if isinstance(cell, str) and cell.strip())
        best = max(best, (known if known >= 2 else 0, filled, -row.number))
    if not best[1]:
        raise SourceError("empty_import")
    return -best[2]


@dataclass(frozen=True)
class ColumnInsight:
    index: int
    header: str
    samples: list[str]
    date_formats: list[DateFormat]
    amount_formats: list[tuple[DecimalSeparator, ThousandsSeparator]]


@dataclass(frozen=True)
class Inspection:
    options: ReadOptions
    encoding_certain: bool
    delimiter_certain: bool
    sheets: list[str]
    rows: int
    columns: list[ColumnInsight]
    proposed: dict[Field, int]


def _insight(index: int, header: str, rows: list[SourceRow]) -> ColumnInsight:
    cells = [row.cells[index] for row in rows if index < len(row.cells)]
    filled = [cell for cell in cells if cell_text(cell)]
    return ColumnInsight(
        index=index,
        header=header,
        samples=[cell_text(cell)[:40] for cell in filled[:3]],
        date_formats=possible_date_formats(filled),
        amount_formats=possible_amount_formats(filled),
    )


def inspect_source(
    content: bytes,
    file_format: str,
    kind: Kind,
    *,
    encoding: Encoding | None = None,
    delimiter: Delimiter | None = None,
    sheet: int = 0,
    header_row: int | None = None,
) -> Inspection:
    """Propose une lecture. Toute option fournie par l'utilisateur est respectée."""
    sheets: list[str] = []
    encoding_certain = delimiter_certain = True
    if file_format == "raw-xlsx":
        encoding = delimiter = None
        sheets, rows = read_workbook(content, sheet)
    else:
        if encoding is None:
            encoding, encoding_certain = detect_encoding(content)
        text = _decode(content, encoding)
        if delimiter is None:
            delimiter, delimiter_certain = detect_delimiter(text)
        rows = list(_csv_rows(text, delimiter))
    options = ReadOptions(
        encoding=encoding,
        delimiter=delimiter,
        sheet=sheet,
        header_row=header_row or detect_header_row(rows),
    )
    table = _table(rows, options.header_row)
    sample = table.rows[:SAMPLE_ROWS]
    return Inspection(
        options=options,
        encoding_certain=encoding_certain,
        delimiter_certain=delimiter_certain,
        sheets=sheets,
        rows=len(table.rows),
        columns=[_insight(index, header, sample) for index, header in enumerate(table.headers)],
        proposed=propose_columns(table.headers, kind),
    )
