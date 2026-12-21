"""Registre des modèles lu par Alembic (P06).

`kora/db/models.py` doit importer chaque module de modèles : Alembic (autogenerate,
`alembic check`) ne voit que les tables enregistrées par ces imports. Un modèle
oublié échappait à la détection de dérive du schéma (cas `IntegrityRun`, #529).

- toute table déclarée par un module de `kora.models` est connue du registre seul,
  vérifié dans un interpréteur neuf (aucun import parasite des autres tests) ;
- aucun modèle SQLAlchemy n'est déclaré hors de `kora/models/`.
"""

import ast
import json
import os
import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "kora"

_TABLES = """
import importlib, json, pkgutil, sys
from kora.db.base import Base
if sys.argv[1] == "tous":
    import kora.models
    for module in pkgutil.iter_modules(kora.models.__path__):
        importlib.import_module(f"kora.models.{module.name}")
else:
    import kora.db.models  # noqa: F401
print(json.dumps(sorted(Base.metadata.tables)))
"""


def _tables(mode: str) -> set[str]:
    # Interpréteur courant et code constant : aucune entrée externe.
    # Sources passées explicitement : le paquet n'a pas à être installé dans l'environnement.
    chemin = os.pathsep.join(filter(None, [str(SRC.parent), os.environ.get("PYTHONPATH")]))
    sortie = subprocess.run(  # noqa: S603
        [sys.executable, "-c", _TABLES, mode],
        capture_output=True,
        text=True,
        check=True,
        env={**os.environ, "PYTHONPATH": chemin},
    ).stdout
    tables: list[str] = json.loads(sortie.strip().splitlines()[-1])
    return set(tables)


def test_registre_connait_toutes_les_tables_des_modeles() -> None:
    registre = _tables("registre")
    toutes = _tables("tous")
    assert len(toutes) >= 90, "trop peu de tables : chargement à revoir"
    assert toutes - registre == set(), "modules de modèles absents de kora/db/models.py"


def test_aucun_modele_hors_du_paquet_models() -> None:
    hors_models = []
    for fichier in SRC.rglob("*.py"):
        if fichier.is_relative_to(SRC / "models"):
            continue
        for node in ast.walk(ast.parse(fichier.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ClassDef) and any(
                isinstance(base, ast.Name) and base.id == "Base" for base in node.bases
            ):
                hors_models.append(f"{fichier.relative_to(SRC)}:{node.name}")
    assert hors_models == []
