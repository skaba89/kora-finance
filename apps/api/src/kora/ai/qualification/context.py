"""Dossier fictif « Kankan Négoce SARL » (GNF) : listes fermées données aux modèles.

Rien ici ne vient d'une base : noms, comptes et tiers sont inventés pour le corpus A11.
Les identifiants sont stables (uuid5) pour que les résultats restent comparables d'une
exécution à l'autre.
"""

from __future__ import annotations

import uuid
from datetime import date

from kora.ai import categorizing, drafting, questions
from kora.ai.guided_drafting import Lists as GuidedLists
from kora.ai.guided_drafting import Option
from kora.ai.sales_drafting import Lists as SalesLists

COMPANY_NAME = "Kankan Négoce SARL"
OWN_NAMES = [COMPANY_NAME, "Kankan Négoce"]
CURRENCY = "GNF"
DECIMALS = 0
TODAY = date(2026, 12, 31)

_NS = uuid.UUID("6f1c1a9e-0a11-4c0b-9a11-a11a11a11a11")


def stable_id(kind: str, key: str) -> uuid.UUID:
    return uuid.uuid5(_NS, f"{kind}:{key}")


# --- Pièces (kora.piece_extraction)

NATURES: list[drafting.NatureOption] = [
    drafting.NatureOption("ACHAT_MARCHANDISES", "Achats de marchandises", True),
    drafting.NatureOption("FOURNITURES", "Fournitures de bureau", True),
    drafting.NatureOption("CARBURANT", "Carburant et lubrifiants", True),
    drafting.NatureOption("LOYER", "Loyer des locaux", False),
    drafting.NatureOption("ELECTRICITE_EAU", "Électricité et eau", True),
    drafting.NatureOption("TELECOM", "Téléphone et internet", True),
    drafting.NatureOption("TRANSPORT", "Transport sur achats", True),
    drafting.NatureOption("ENTRETIEN", "Entretien et réparations", True),
    drafting.NatureOption("HONORAIRES", "Honoraires", True),
    drafting.NatureOption("FRAIS_BANCAIRES", "Frais bancaires", False),
]

# --- Relevés (kora.statement_categories)

STATEMENT_ACCOUNTS: list[categorizing.AccountOption] = [
    categorizing.AccountOption(str(stable_id("compte", n)), n, label)
    for n, label in (
        ("401", "Fournisseurs"),
        ("411", "Clients"),
        ("421", "Personnel, rémunérations dues"),
        ("431", "Sécurité sociale (CNSS)"),
        ("447", "État, impôts retenus à la source"),
        ("571", "Caisse siège"),
        ("585", "Virements de fonds"),
        ("601", "Achats de marchandises"),
        ("6042", "Achats de carburant"),
        ("605", "Eau et électricité"),
        ("622", "Locations et loyers"),
        ("624", "Entretien et réparations"),
        ("628", "Frais de télécommunications"),
        ("631", "Frais bancaires"),
        ("701", "Ventes de marchandises"),
        ("706", "Services vendus"),
    )
]

# --- Questions (kora.question_plan)

FISCAL_YEARS: list[questions.FiscalYearOption] = [
    questions.FiscalYearOption(date(2025, 1, 1), date(2025, 12, 31), True),
    questions.FiscalYearOption(date(2026, 1, 1), date(2026, 12, 31), False),
]
QUESTION_ACCOUNTS: list[questions.AccountOption] = [
    questions.AccountOption(n, label)
    for n, label in (
        ("401", "Fournisseurs"),
        ("411", "Clients"),
        ("5211", "Banque Ecobank"),
        ("5212", "Banque Orabank"),
        ("5551", "Orange Money"),
        ("5552", "MTN Mobile Money"),
        ("571", "Caisse siège"),
        ("601", "Achats de marchandises"),
        ("622", "Locations et loyers"),
        ("661", "Rémunérations du personnel"),
        ("701", "Ventes de marchandises"),
        ("706", "Services vendus"),
    )
]

# --- Saisie guidée (kora.guided_draft) : numéros = comptes

_GUIDED_NATURES = [
    ("701", "Ventes de marchandises", "PRODUIT", True),
    ("706", "Prestations de services", "PRODUIT", True),
    ("601", "Achats de marchandises", "CHARGE", True),
    ("6042", "Carburant", "CHARGE", True),
    ("605", "Eau et électricité", "CHARGE", True),
    ("622", "Loyer", "CHARGE", False),
    ("628", "Téléphone et internet", "CHARGE", True),
    ("661", "Salaires", "CHARGE", False),
]
_GUIDED_TREASURY = [
    ("571", "Caisse siège"),
    ("5211", "Banque Ecobank"),
    ("5551", "Orange Money"),
]
_GUIDED_PARTIES = [
    ("4111", "Boulangerie de Kaloum", "CLIENT"),
    ("4112", "Quincaillerie du Niger SARL", "CLIENT"),
    ("4113", "Hôtel Mamaya", "CLIENT"),
    ("4011", "SOGUICOM SARL", "FOURNISSEUR"),
    ("4012", "Transports Fria Express", "FOURNISSEUR"),
    ("4013", "Électricité Kindia Services", "FOURNISSEUR"),
]

GUIDED_LISTS = GuidedLists.bounded(
    natures=[
        Option(stable_id("nature", n), n, label, sense, vat)
        for n, label, sense, vat in _GUIDED_NATURES
    ],
    treasury=[Option(stable_id("tresorerie", n), n, label) for n, label in _GUIDED_TREASURY],
    parties=[Option(stable_id("tiers", n), n, label, sense) for n, label, sense in _GUIDED_PARTIES],
)

# --- Ventes (kora.sales_draft) : `number` = rang du client, code du taux

SALES_LISTS = SalesLists.bounded(
    clients=[
        Option(stable_id("client", label), str(i), label, "CLIENT")
        for i, label in enumerate(
            ("Boulangerie de Kaloum", "Quincaillerie du Niger SARL", "Hôtel Mamaya"), start=1
        )
    ],
    taxes=[
        Option(stable_id("taxe", "TVA_NORMAL"), "TVA_NORMAL", "TVA normale (18 %)"),
        Option(stable_id("taxe", "TVA_EXONERE"), "TVA_EXONERE", "TVA exonérée (0 %)"),
    ],
)


def option_number(options: list[Option], option_id: str | None) -> str | None:
    """Numéro (compte, code) d'une option à partir de l'identifiant rendu par `check`."""
    if option_id is None:
        return None
    for option in options:
        if str(option.id) == option_id:
            return option.number
    return "?"
