"""Jeux de démonstration et de recette relatifs à l'année d'exécution.

Au 1er janvier 2027, les scripts de remplissage créaient encore un exercice 2026 écrit
en dur : la démonstration ne pouvait plus rien saisir à la date du jour. Tests purs,
sans base de données.
"""

from __future__ import annotations

import ast
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from kora.scripts import seed_demo, seed_platform_recette


@pytest.mark.parametrize(
    ("jour", "attendu"),
    [
        (date(2027, 1, 1), 2026),  # changement d'année : scénario de l'an passé
        (date(2027, 9, 30), 2026),
        (date(2027, 10, 1), 2027),  # fenêtre de démonstration atteinte
        (date(2027, 12, 31), 2027),
        (date(2028, 2, 29), 2027),  # année bissextile
    ],
)
def test_annee_du_scenario(jour: date, attendu: int) -> None:
    assert seed_demo.scenario_year(jour) == attendu


def test_scenario_jamais_futur_et_exercices_enchaines() -> None:
    """Le scénario ne dépasse pas aujourd'hui de plus que la fenêtre documentée ; l'exercice
    courant suit celui du scénario sans trou ni chevauchement."""
    today = date.today()  # noqa: DTZ011 — même référence que le script
    debut, fin = seed_demo.FISCAL_YEAR
    assert (debut, fin) == (date(seed_demo.ANNEE, 1, 1), date(seed_demo.ANNEE, 12, 31))
    assert debut <= today
    assert seed_demo.CURRENT_FISCAL_YEAR[0] == date(seed_demo.ANNEE + 1, 1, 1)
    assert debut <= seed_demo.DEMO_TODAY_FALLBACK <= fin
    assert seed_demo.DEMO_WINDOW[0] <= seed_demo.DEMO_TODAY_FALLBACK <= seed_demo.DEMO_WINDOW[1]


def test_aucune_annee_ecrite_en_dur_ni_29_fevrier() -> None:
    """Les dates du scénario sont toutes construites depuis ANNEE, et aucune n'est un
    29 février (invalide une année sur quatre)."""
    source = Path(seed_demo.__file__).read_text(encoding="utf-8")
    appels = [
        node
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "date"
        and len(node.args) == 3
    ]
    assert appels, "aucune date du scénario trouvée"
    for appel in appels:
        annee, mois, jour = appel.args
        assert not isinstance(annee, ast.Constant), ast.unparse(appel)
        assert isinstance(mois, ast.Constant)
        assert isinstance(jour, ast.Constant)
        assert (mois.value, jour.value) != (2, 29), ast.unparse(appel)


def test_exercice_de_recette_couvre_aujourdhui_et_l_an_passe() -> None:
    debut, fin = seed_platform_recette.FISCAL_YEAR
    annee = datetime.now(UTC).year
    assert debut == date(annee - 1, 1, 1)
    assert fin == date(annee, 12, 31)  # 24 mois : plafond d'un premier exercice
