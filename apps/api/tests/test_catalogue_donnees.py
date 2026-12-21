"""Catalogue des données (P2-08c).

Recette : chaque table du schéma est décrite (docstring de son modèle), et le catalogue
committé `docs/CATALOGUE_DONNEES.md` est exactement celui que produit le code : une table
ajoutée sans description ou sans régénération du catalogue fait échouer la CI.
"""

from pathlib import Path

from kora.db.base import Base
from kora.db.catalogue import description, mappers, render_markdown, table_of

REPO_ROOT = Path(__file__).resolve().parents[3]


def test_chaque_table_a_un_modele_decrit() -> None:
    tables = set(Base.metadata.tables)
    decrites = {table_of(m).name for m in mappers() if description(m)}
    assert tables == decrites, f"Tables sans description : {sorted(tables - decrites)}"


def test_catalogue_committe_a_jour() -> None:
    documented = (REPO_ROOT / "docs" / "CATALOGUE_DONNEES.md").read_text(encoding="utf-8")
    assert documented == render_markdown(), "Lancer `make data-catalogue` et committer."


def test_catalogue_signale_isolation_et_references() -> None:
    rendu = render_markdown()
    assert "| [`journal_lines`](#journal_lines) | ledger | Dossier (RLS) |" in rendu
    assert "| [`users`](#users) | identity | Plateforme |" in rendu
    assert "`accounts.id`" in rendu
