"""Lecture d'un export quelconque : détections bornées, formats explicites, refus."""

import csv
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO, StringIO

import pytest
from hypothesis import given
from hypothesis import strategies as st
from openpyxl import Workbook

from kora.accounting import import_source
from kora.accounting.import_source import (
    ReadOptions,
    SourceError,
    detect_delimiter,
    detect_encoding,
    inspect_source,
    looks_like_formula,
    parse_amount,
    parse_date,
    possible_amount_formats,
    possible_date_formats,
    propose_columns,
    read_table,
)

ENTETE = "Code jnl;N° pièce;Date;N° compte;Libellé écriture;Débit;Crédit\n"
LIGNE = "VTE;F-1;15/03/2026;571000;Vente à Kaloum;1 500 000;\n"


def _xlsx(*rows: list[object], sheets: tuple[str, ...] = ("Journal",)) -> bytes:
    workbook = Workbook()
    first = workbook.active
    assert first is not None
    first.title = sheets[0]
    for row in rows:
        first.append(row)
    for name in sheets[1:]:
        workbook.create_sheet(name).append(["Compte", "Solde"])
    stream = BytesIO()
    workbook.save(stream)
    workbook.close()
    return stream.getvalue()


# --- Encodages


@pytest.mark.parametrize(
    ("codec", "attendu", "certain"),
    [
        ("utf-8", "utf-8", True),
        ("utf-8-sig", "utf-8", True),
        ("utf-16", "utf-16", True),
        ("cp1252", "cp1252", False),
    ],
)
def test_encodage_detecte(codec: str, attendu: str, certain: bool) -> None:
    contenu = (ENTETE + LIGNE).encode(codec)
    assert detect_encoding(contenu) == (attendu, certain)
    lecture = inspect_source(contenu, "raw-csv", "journal")
    assert lecture.options.encoding == attendu
    assert lecture.columns[4].header == "Libellé écriture"


def test_encodage_impose_par_l_utilisateur() -> None:
    """Un export DOS (cp850) est lisible en cp1252, mais faux : le choix prime."""
    contenu = (ENTETE + LIGNE).encode("cp850")
    assert inspect_source(contenu, "raw-csv", "journal").columns[5].header != "Débit"
    lecture = inspect_source(contenu, "raw-csv", "journal", encoding="cp850")
    assert lecture.columns[5].header == "Débit"


@pytest.mark.parametrize("contenu", [b"a;b\n\x00;1\n", b"\x81\x8d;b\n1;2\n"])
def test_contenu_binaire_refuse(contenu: bytes) -> None:
    with pytest.raises(SourceError) as erreur:
        inspect_source(contenu, "raw-csv", "journal")
    assert erreur.value.code == "invalid_encoding"


# --- Séparateurs et en-têtes


@pytest.mark.parametrize("separateur", [";", ",", "\t", "|"])
def test_separateur_detecte(separateur: str) -> None:
    flux = StringIO()
    ecrivain = csv.writer(flux, delimiter=separateur)
    ecrivain.writerow(["Journal", "Pièce", "Date", "Compte", "Libellé", "Débit", "Crédit"])
    for n in range(5):
        ecrivain.writerow(
            ["VT", n, "15/03/2026", "571", "Vente, au comptant; cash", "1500,00", "0"]
        )
    assert detect_delimiter(flux.getvalue()) == (separateur, True)


def test_decimales_a_virgule_ne_trompent_pas_le_separateur() -> None:
    texte = "Compte;Débit;Crédit\n" + "571;1500,00;0,00\n" * 10
    assert detect_delimiter(texte) == (";", True)


def test_separateur_introuvable_non_certain() -> None:
    assert detect_delimiter("Compte\n571\n") == (";", False)


def test_entete_decalee_apres_des_lignes_de_titre() -> None:
    contenu = (
        "Société Exemple SARL;;;;;;\n\nJournal général du 01/01/2026 au 31/12/2026;;;;;;\n"
        + ENTETE
        + LIGNE
    ).encode()
    lecture = inspect_source(contenu, "raw-csv", "journal")
    assert lecture.options.header_row == 4
    assert lecture.rows == 1
    assert lecture.proposed == {
        "journal": 0,
        "entry": 1,
        "date": 2,
        "account": 3,
        "label": 4,
        "debit": 5,
        "credit": 6,
    }


def test_entete_anglaise_et_colonnes_inconnues() -> None:
    proposees = propose_columns(
        ["Voucher No.", "Posting Date", "Account Code", "Memo", "Amount", "Dr/Cr", "Budget"],
        "journal",
    )
    assert proposees == {
        "entry": 0,
        "date": 1,
        "account": 2,
        "label": 3,
        "amount": 4,
        "direction": 5,
    }
    assert propose_columns(["Zone 1", "Zone 2"], "journal") == {}


def test_balance_les_soldes_priment_sur_les_mouvements() -> None:
    entetes = ["Compte", "Intitulé", "Débit", "Crédit", "Solde débiteur", "Solde créditeur"]
    assert propose_columns(entetes, "opening_balance") == {
        "account": 0,
        "label": 1,
        "debit": 4,
        "credit": 5,
    }


def test_detection_bornee_aux_premieres_lignes() -> None:
    """Un en-tête au-delà de la fenêtre n'est pas cherché : l'utilisateur l'indique."""
    contenu = ("titre;x\n" * 40 + ENTETE + LIGNE).encode()
    assert inspect_source(contenu, "raw-csv", "journal").options.header_row == 1
    lecture = inspect_source(contenu, "raw-csv", "journal", header_row=41)
    assert lecture.proposed["account"] == 3


@pytest.mark.parametrize(
    ("contenu", "code"),
    [
        (b"", "empty_import"),
        (b"\n\n", "empty_import"),
        (ENTETE.encode(), "empty_import"),
        (b'a;b\n"1;2\n', "invalid_csv"),
        ((";".join(f"c{n}" for n in range(61)) + "\n1\n").encode(), "too_many_columns"),
    ],
)
def test_fichiers_csv_refuses(contenu: bytes, code: str) -> None:
    with pytest.raises(SourceError) as erreur:
        inspect_source(contenu, "raw-csv", "journal")
    assert erreur.value.code == code


def test_plafonds_de_taille_et_de_lignes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(import_source, "MAX_IMPORT_ROWS", 2)
    options = ReadOptions("utf-8", ";", 0, 1)
    with pytest.raises(SourceError) as erreur:
        read_table(b"a;b\n1;2\n1;2\n1;2\n", "raw-csv", options)
    assert (erreur.value.code, erreur.value.row) == ("row_limit", 4)
    monkeypatch.setattr(import_source, "MAX_CSV_BYTES", 5)
    with pytest.raises(SourceError) as erreur:
        read_table(b"a;b\n1;2\n", "raw-csv", options)
    assert erreur.value.code == "file_size_limit"


# --- Classeurs


def _excel_date(*parties: int) -> datetime:
    """Un classeur n'a pas de fuseau : date naïve, comme openpyxl la relit."""
    return datetime(*parties)  # type: ignore[arg-type]  # noqa: DTZ001


def test_xlsx_dates_natives_et_nombres_exacts() -> None:
    contenu = _xlsx(
        ["Compte", "Date", "Montant"],
        [571000, _excel_date(2026, 3, 15, 10, 30), 1500000],
        ["701", _excel_date(2026, 3, 15), 1500000.5],
        [701.0, None, None],
    )
    table = read_table(contenu, "raw-xlsx", ReadOptions(None, None, 0, 1))
    assert table.rows[0].cells == [571000, date(2026, 3, 15), 1500000]
    assert table.rows[1].cells[2] == Decimal("1500000.5")
    assert table.rows[2].cells[0] == 701
    lecture = inspect_source(contenu, "raw-xlsx", "journal")
    # Vraies dates : aucune ambiguïté, le format ISO est proposé seul.
    assert lecture.columns[1].date_formats == ["YYYY-MM-DD"]
    assert lecture.columns[1].samples[0] == "2026-03-15"


def test_xlsx_choix_de_la_feuille() -> None:
    contenu = _xlsx(["x", "y"], [1, 2], sheets=("Notes", "Balance"))
    with pytest.raises(SourceError) as erreur:
        inspect_source(contenu, "raw-xlsx", "opening_balance", sheet=1)
    assert erreur.value.code == "empty_import"
    assert inspect_source(contenu, "raw-xlsx", "journal").sheets == ["Notes", "Balance"]
    with pytest.raises(SourceError) as erreur:
        inspect_source(contenu, "raw-xlsx", "journal", sheet=2)
    assert erreur.value.code == "unknown_sheet"


def test_xlsx_formules_et_fichiers_corrompus_refuses() -> None:
    for contenu, code in (
        (_xlsx(["Compte", "Débit"], ["571", "=1+1"]), "formula_not_allowed"),
        (_xlsx(["c"] * 61, ["1"]), "column_count"),
        (b"PK\x03\x04 pas un classeur", "invalid_xlsx"),
    ):
        with pytest.raises(SourceError) as erreur:
            inspect_source(contenu, "raw-xlsx", "journal")
        assert erreur.value.code == code


# --- Montants


@pytest.mark.parametrize(
    ("brut", "decimales", "milliers", "attendu"),
    [
        ("", "none", "none", 0),
        ("1500", "none", "none", 1500),
        ("1 500 000", "none", "space", 1500000),
        ("1\u202f500\u00a0000,00", ",", "space", 1500000),
        ("1.500.000,00", ",", ".", 1500000),
        ("1,500,000.00", ".", ",", 1500000),
        ("1'500'000", "none", "'", 1500000),
        ("1.500", "none", ".", 1500),
        ("1500", ",", "space", 1500),
        ("-1 500", "none", "space", -1500),
        ("\u22121500", "none", "none", -1500),
        ("1500.0000", ".", "none", 1500),
        ("0,000", ",", "none", 0),
        (1500, "none", "none", 1500),
    ],
)
def test_montant_lu_exactement(
    brut: str | int,
    decimales: import_source.DecimalSeparator,
    milliers: import_source.ThousandsSeparator,
    attendu: int,
) -> None:
    assert parse_amount(brut, decimales, milliers) == attendu


@pytest.mark.parametrize(
    ("brut", "decimales", "milliers", "code"),
    [
        ("1500,50", ",", "none", "fractional_amount"),
        (Decimal("0.5"), "none", "none", "fractional_amount"),
        ("1.000", ".", "none", "ambiguous_amount"),
        ("12,000", ",", "space", "ambiguous_amount"),
        ("1 500", "none", "none", "invalid_amount"),
        ("15 00", "none", "space", "invalid_amount"),
        ("1.50", "none", ".", "invalid_amount"),
        ("1,500", "none", "none", "invalid_amount"),
        ("1e3", "none", "none", "invalid_amount"),
        ("(1500)", "none", "none", "invalid_amount"),
        ("1500 GNF", "none", "space", "invalid_amount"),
        ("\u0661\u0662", "none", "none", "invalid_amount"),
        ("10000000000001", "none", "none", "amount_limit"),
        (date(2026, 1, 1), "none", "none", "invalid_amount"),
    ],
)
def test_montant_refuse_jamais_arrondi(
    brut: import_source.Cell,
    decimales: import_source.DecimalSeparator,
    milliers: import_source.ThousandsSeparator,
    code: str,
) -> None:
    with pytest.raises(SourceError) as erreur:
        parse_amount(brut, decimales, milliers)
    assert erreur.value.code == code


@given(st.integers(min_value=-(10**13), max_value=10**13))
def test_montant_aller_retour_tous_formats(valeur: int) -> None:
    groupe = f"{valeur:,}"
    assert parse_amount(str(valeur), "none", "none") == valeur
    assert parse_amount(groupe + ".00", ".", ",") == valeur
    assert parse_amount(groupe.replace(",", " ") + ",00", ",", "space") == valeur


def test_format_de_montant_propose_seulement_si_unique() -> None:
    assert possible_amount_formats(["1500", "", "20"]) == [("none", "none")]
    assert possible_amount_formats(["1 500,00", "20"]) == [(",", "space")]
    assert possible_amount_formats(["1.500.000", "1.500"]) == [("none", ".")]
    # « 1.500 » : milliers ou décimales ? Les deux lectures sont rendues.
    assert possible_amount_formats(["1.500"]) == [("none", "."), (".", "none")]
    assert possible_amount_formats(["Vente"]) == []


# --- Dates


def test_dates_ambigues_jamais_devinees() -> None:
    assert possible_date_formats(["03/04/2026", "05/06/2026"]) == ["DD/MM/YYYY", "MM/DD/YYYY"]
    assert possible_date_formats(["03/04/2026", "25/06/2026"]) == ["DD/MM/YYYY"]
    assert possible_date_formats(["20260315"]) == ["YYYYMMDD"]
    assert possible_date_formats([date(2026, 1, 1)]) == ["YYYY-MM-DD"]
    assert possible_date_formats(["", ""]) == []
    assert parse_date("03/04/2026", "DD/MM/YYYY") == date(2026, 4, 3)
    assert parse_date("03/04/2026", "MM/DD/YYYY") == date(2026, 3, 4)
    assert parse_date("15.03.26", "DD/MM/YY") == date(2026, 3, 15)
    assert parse_date("2026-03-15 00:00:00", "YYYY-MM-DD") == date(2026, 3, 15)
    assert parse_date(date(2026, 3, 15), "MM/DD/YYYY") == date(2026, 3, 15)


@pytest.mark.parametrize("brut", ["31/02/2026", "15/03/26", "", "46096", "15 mars 2026"])
def test_dates_refusees(brut: str) -> None:
    with pytest.raises(SourceError) as erreur:
        parse_date(brut, "DD/MM/YYYY")
    assert erreur.value.code == "invalid_date"


# --- Injection de formules


@pytest.mark.parametrize(
    "texte", ["=1+1", "@SUM(A1)", "+cmd|' /C calc'!A0", "-2+3+cmd|' /C calc'!A0", "=HYPERLINK(1)"]
)
def test_formules_reconnues(texte: str) -> None:
    assert looks_like_formula(texte)


@pytest.mark.parametrize("texte", ["- remise 10 %", "+ frais", "Vente = 2 lots", "a@b.gn"])
def test_libelles_ordinaires_acceptes(texte: str) -> None:
    assert not looks_like_formula(texte)
