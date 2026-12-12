"""Correspondances : traduction exacte, anomalies par ligne, doublons, rapprochement."""

from datetime import date
from typing import Any

import pytest
from pydantic import ValidationError

from kora.accounting.import_business import ImportCatalog, ImportPeriod, validate_import
from kora.accounting.import_mapping import (
    MappingConfig,
    MappingOutcome,
    OpeningSpec,
    Targets,
    apply_mapping,
    suggest_account,
)
from kora.accounting.import_source import SourceError, read_table

JOURNAUX = {"VT": "VENTES", "BQ": "TRESORERIE", "AN": "A_NOUVEAUX"}
COMPTES = frozenset({"101", "411", "5711", "521", "701", "4431"})
CIBLES = Targets(JOURNAUX, COMPTES)
CATALOGUE = ImportCatalog(
    journals=dict.fromkeys(JOURNAUX, True),
    accounts=dict.fromkeys(COMPTES, True),
    periods=[ImportPeriod(date(2026, 1, 1), date(2026, 12, 31), True)],
)
ENTETES = ["Jnl", "Pièce", "Date", "Compte", "Libellé", "Débit", "Crédit"]
CHAMPS = ["journal", "entry", "date", "account", "label", "debit", "credit"]


def _colonnes(champs: list[str], entetes: list[str]) -> dict[str, Any]:
    return {
        champ: {"index": n, "header": entete}
        for n, (champ, entete) in enumerate(zip(champs, entetes, strict=True))
    }


def _config(**champs: Any) -> MappingConfig:
    return MappingConfig.model_validate(
        {
            "kind": "journal",
            "read": {"encoding": "utf-8", "delimiter": ";", "header_row": 1},
            "columns": _colonnes(CHAMPS, ENTETES),
            "date_format": "DD/MM/YYYY",
            "amount_mode": "debit_credit",
            "decimal_separator": ",",
            "thousands_separator": "space",
            "accounts": {"571000": "5711"},
            "journals": {"VTE": "VT"},
            **champs,
        }
    )


def _appliquer(
    lignes: str,
    config: MappingConfig,
    *,
    entetes: list[str] = ENTETES,
    opening: OpeningSpec | None = None,
) -> MappingOutcome:
    contenu = (";".join(entetes) + "\n" + lignes).encode()
    table = read_table(contenu, "raw-csv", config.read.options())
    return apply_mapping(table, config, CIBLES, opening=opening)


def _codes(outcome: MappingOutcome) -> list[tuple[int, str]]:
    return [(issue.row, issue.code) for issue in outcome.issues]


VENTE = (
    "VTE;F-1;15/03/2026;571000;Encaissement;1 180 000,00;\n"
    "VTE;F-1;15/03/2026;701;Vente de riz;;1 000 000,00\n"
    "VTE;F-1;15/03/2026;4431;;;180 000,00\n"
)


def test_sortie_controlee_par_le_circuit_existant() -> None:
    resultat = _appliquer(VENTE, _config())
    assert resultat.issues == []
    rapport = validate_import(resultat.content, file_format="mapped", catalog=CATALOGUE)
    assert rapport.valid
    assert (rapport.rows, rapport.entries) == (3, 1)
    assert rapport.debit == rapport.credit == 1_180_000
    assert resultat.source_debit == resultat.source_credit == 1_180_000
    # Le libellé propre à chaque ligne survit ; l'écriture prend le premier.
    lignes = resultat.content.decode().splitlines()
    assert lignes[1] == "VT;F-1;2026-03-15;5711;Encaissement;1180000;0;;2"
    assert lignes[2] == "VT;F-1;2026-03-15;701;Encaissement;0;1000000;Vente de riz;3"


def test_anomalies_designent_les_lignes_du_fichier_source() -> None:
    """Lignes vides et en-tête décalé : le contrôle rend la ligne d'origine."""
    resultat = _appliquer("\n\nVT;1;15/03/2026;701;Vente;10;\n", _config())
    rapport = validate_import(resultat.content, file_format="mapped", catalog=CATALOGUE)
    assert [(i.row, i.code) for i in rapport.issues] == [(4, "unbalanced_entry")]
    assert resultat.blank_rows == 2
    assert resultat.differences() == [(4, 10)]


def test_valeurs_non_resolues_listees_avec_suggestion() -> None:
    resultat = _appliquer(
        "VTE;1;15/03/2026;57110000;Vente;10;\nXX;1;15/03/2026;411DUPONT;Vente;;10\n"
        "VTE;2;15/03/2026;999;Vente;10;\n",
        _config(accounts={}, journals={}),
    )
    assert [(m.source, m.status, m.suggestion) for m in resultat.accounts] == [
        ("411DUPONT", "unresolved", "411"),
        ("57110000", "unresolved", "5711"),
        ("999", "unresolved", None),
    ]
    assert [(m.source, m.rows, m.status) for m in resultat.journals] == [
        ("VTE", 2, "unresolved"),
        ("XX", 1, "unresolved"),
    ]
    assert (2, "unresolved_account") in _codes(resultat)
    assert resultat.lines == []


def test_correspondance_vers_un_compte_absent_reste_non_resolue() -> None:
    resultat = _appliquer(VENTE, _config(accounts={"571000": "571"}))
    assert [m.status for m in resultat.accounts if m.source == "571000"] == ["unresolved"]


@pytest.mark.parametrize(
    ("ligne", "code"),
    [
        ("VT;1;15/03/2026;701;V;10,50;", "fractional_amount"),
        ("VT;1;15/03/2026;701;V;1,000;", "ambiguous_amount"),
        ("VT;1;15/03/2026;701;V;-10;", "negative_amount"),
        ("VT;1;15/03/2026;701;V;10;10", "both_sides"),
        ("VT;1;15/03/2026;701;V;;", "zero_amount"),
        ("VT;1;03/15/2026;701;V;10;", "invalid_date"),
        ("VT;1;15/03/2026;;V;10;", "missing_account"),
        ("VT;;15/03/2026;701;V;10;", "missing_entry"),
        (";1;15/03/2026;701;V;10;", "missing_journal"),
        ("VT;1;15/03/2026;701;=1+1;10;", "formula_not_allowed"),
        ("VT;@x;15/03/2026;701;V;10;", "formula_not_allowed"),
        ("VT;1;15/03/2026;701;V;10;;reste", "column_count"),
        ("VT;1;15/03/2026;701;;10;", "missing_label"),
    ],
)
def test_anomalies_par_ligne(ligne: str, code: str) -> None:
    resultat = _appliquer(ligne + "\n", _config())
    assert (2, code) in _codes(resultat)
    assert resultat.lines == []
    assert resultat.rejected_rows == 1


def test_anomalie_sans_contenu_et_sans_fausse_consequence() -> None:
    resultat = _appliquer(
        "VT;S3CRET;15/03/2026;701;V;x;\nVT;S3CRET;15/03/2026;701;V;;5\n", _config()
    )
    assert "S3CRET" not in repr(resultat.issues)
    assert resultat.unreadable_amounts == 1
    # L'écriture est amputée de sa ligne en anomalie : son écart n'est pas signalé en plus.
    assert resultat.differences() == []


def test_montant_signe_et_montant_avec_sens() -> None:
    entetes = ["Jnl", "Pièce", "Date", "Compte", "Libellé", "Montant"]
    champs = [*CHAMPS[:5], "amount"]
    signe = _config(columns=_colonnes(champs, entetes), amount_mode="signed")
    lignes = "VT;1;15/03/2026;411;V;10\nVT;1;15/03/2026;701;V;-10\n"
    resultat = _appliquer(lignes, signe, entetes=entetes)
    assert [(li.debit, li.credit) for li in resultat.lines] == [(10, 0), (0, 10)]
    inverse = signe.model_copy(update={"positive_is": "credit"})
    resultat = _appliquer(lignes, inverse, entetes=entetes)
    assert [(li.debit, li.credit) for li in resultat.lines] == [(0, 10), (10, 0)]

    entetes = [*entetes, "Sens"]
    sens = _config(
        columns=_colonnes([*champs, "direction"], entetes),
        amount_mode="amount_direction",
        debit_values=["D"],
        credit_values=["C"],
    )
    resultat = _appliquer(
        "VT;1;15/03/2026;411;V;10;d\nVT;1;15/03/2026;701;V;10;C\nVT;1;15/03/2026;701;V;10;X\n",
        sens,
        entetes=entetes,
    )
    assert [(li.debit, li.credit) for li in resultat.lines] == [(10, 0), (0, 10)]
    assert _codes(resultat) == [(4, "unknown_direction")]


def test_lignes_ignorees_sur_demande_et_comptees() -> None:
    lignes = VENTE + "VTE;F-1;15/03/2026;701;Nul;0;0\n;;;;TOTAL;1 180 000;1 180 000\n"
    assert {code for _, code in _codes(_appliquer(lignes, _config()))} >= {
        "zero_amount",
        "missing_account",
    }
    resultat = _appliquer(lignes, _config(ignore_zero_rows=True, ignore_rows_without_account=True))
    assert resultat.issues == []
    assert resultat.ignored_rows == 2
    assert resultat.ignored_debit == resultat.ignored_credit == 1_180_000
    rapport = validate_import(resultat.content, file_format="mapped", catalog=CATALOGUE)
    assert resultat.source_debit - resultat.ignored_debit == rapport.debit


def test_doublons_internes_signales_jamais_retires() -> None:
    lignes = VENTE + VENTE.replace("F-1", "F-2")
    resultat = _appliquer(lignes, _config())
    assert [(w.row, w.code) for w in resultat.warnings] == [(5, "duplicate_entry")]
    assert len(resultat.lines) == 6
    repetee = _appliquer("VT;1;15/03/2026;701;V;;5\nVT;1;15/03/2026;701;V;;5\n", _config())
    assert [(w.row, w.code) for w in repetee.warnings] == [(3, "duplicate_line")]


def test_numeros_de_piece_reutilises_a_des_dates_differentes() -> None:
    lignes = (
        "VT;1;15/01/2026;411;V;10;\nVT;1;15/01/2026;701;V;;10\n"
        "VT;1;15/02/2026;411;V;20;\nVT;1;15/02/2026;701;V;;20\n"
    )
    par_piece = _appliquer(lignes, _config())
    rapport = validate_import(par_piece.content, file_format="mapped", catalog=CATALOGUE)
    assert "inconsistent_entry" in {issue.code for issue in rapport.issues}
    par_date = _appliquer(lignes, _config(entry_key="journal_piece_date"))
    rapport = validate_import(par_date.content, file_format="mapped", catalog=CATALOGUE)
    assert rapport.valid
    assert rapport.entries == 2
    assert {li.entry for li in par_date.lines} == {"1 (2026-01-15)", "1 (2026-02-15)"}


def test_profil_applique_a_un_autre_fichier_refuse() -> None:
    with pytest.raises(SourceError) as erreur:
        _appliquer(VENTE, _config(), entetes=[*ENTETES[:5], "Crédit", "Débit"])
    assert erreur.value.code == "header_mismatch"


@pytest.mark.parametrize(
    "modification",
    [
        {"date_format": None},
        {"columns": _colonnes(CHAMPS[1:], ENTETES[1:])},
        {"amount_mode": "signed"},
        {"decimal_separator": ".", "thousands_separator": "."},
        {"aggregate_accounts": True},
        {"accounts": {"571": "inconnu"}},
        {"version": 2},
        {"inconnu": 1},
    ],
)
def test_configuration_incoherente_refusee(modification: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        _config(**modification)


def test_suggestions_de_comptes() -> None:
    assert suggest_account("70100000", COMPTES) == "701"
    assert suggest_account("411001", COMPTES) == "411"
    assert suggest_account("9", COMPTES) is None


# --- Balance d'ouverture

OUVERTURE = OpeningSpec("AN", date(2026, 1, 1), "Balance d'ouverture")


def _balance(**champs: Any) -> MappingConfig:
    entetes = ["Compte", "Intitulé", "Solde débiteur", "Solde créditeur"]
    return MappingConfig.model_validate(
        {
            "kind": "opening_balance",
            "read": {"encoding": "utf-8", "delimiter": ";", "header_row": 1},
            "columns": _colonnes(["account", "label", "debit", "credit"], entetes),
            "amount_mode": "debit_credit",
            "decimal_separator": "none",
            "thousands_separator": "none",
            "accounts": {"411A": "411", "411B": "411"},
            **champs,
        }
    )


def _ouvrir(lignes: str, **champs: Any) -> MappingOutcome:
    config = _balance(**champs)
    return _appliquer(
        lignes,
        config,
        entetes=[ref.header for ref in config.columns.values()],
        opening=OUVERTURE,
    )


def test_balance_devient_une_seule_ecriture() -> None:
    resultat = _ouvrir("101;Capital;;100\n411A;Alpha;60;\n411B;Bêta;40;\n")
    rapport = validate_import(resultat.content, file_format="mapped", catalog=CATALOGUE)
    assert rapport.valid
    assert (rapport.entries, rapport.rows, rapport.debit) == (1, 3, 100)
    assert {(li.journal, li.entry, li.day) for li in resultat.lines} == {
        ("AN", "OUVERTURE 2026-01-01", date(2026, 1, 1))
    }


def test_balance_regroupee_par_compte_sans_compensation() -> None:
    resultat = _ouvrir(
        "101;Capital;;90\n411A;A;60;\n411B;B;40;\n411A;A;;10\n", aggregate_accounts=True
    )
    assert [(li.account, li.debit, li.credit) for li in resultat.lines] == [
        ("101", 0, 90),
        ("411", 100, 0),
        ("411", 0, 10),
    ]
    assert [(w.row, w.code) for w in resultat.warnings] == [(5, "duplicate_account")]


def test_balance_compte_de_gestion_signale() -> None:
    resultat = _ouvrir("701;Ventes;;100\n411A;Alpha;100;\n")
    assert [(w.row, w.code) for w in resultat.warnings] == [(2, "income_account_in_opening")]


def test_balance_de_plus_de_500_lignes_refusee_sauf_regroupement() -> None:
    lignes = "101;Capital;;600\n" + "411A;Client;1;\n" * 600
    for regrouper, valide in ((False, False), (True, True)):
        resultat = _ouvrir(lignes, aggregate_accounts=regrouper)
        rapport = validate_import(resultat.content, file_format="mapped", catalog=CATALOGUE)
        assert rapport.valid is valide
        if not valide:
            assert [issue.code for issue in rapport.issues] == ["entry_line_limit"]
