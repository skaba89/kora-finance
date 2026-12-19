"""Catalogue des données (P2-08c) : description de chaque table, générée depuis les modèles.

Source unique : les modèles SQLAlchemy (docstring, colonnes, clés étrangères). Le fichier
`docs/CATALOGUE_DONNEES.md` est produit par `make data-catalogue` et vérifié par
`tests/test_catalogue_donnees.py` : toute nouvelle table doit être décrite et le catalogue
committé à jour.
"""

import inspect

from sqlalchemy import ColumnElement, Table
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Mapper

import kora.db.models  # noqa: F401 — enregistre tous les modèles
from kora.db.base import Base

_DIALECT = postgresql.dialect()  # type: ignore[no-untyped-call]


def mappers() -> list[Mapper[object]]:
    """Modèles triés par domaine (module) puis par nom de table."""
    return sorted(Base.registry.mappers, key=lambda m: (_domain(m), table_of(m).name))


def table_of(mapper: Mapper[object]) -> Table:
    """Table d'un modèle (tous les modèles Kora sont mappés sur une table unique)."""
    table = mapper.local_table
    assert isinstance(table, Table)  # noqa: S101 — invariant des modèles déclaratifs
    return table


def _domain(mapper: Mapper[object]) -> str:
    return mapper.class_.__module__.rsplit(".", 1)[-1]


def description(mapper: Mapper[object]) -> str:
    """Premier paragraphe de la docstring du modèle, sur une ligne ("" si absente)."""
    doc = inspect.cleandoc(mapper.class_.__doc__ or "")
    return " ".join(doc.split("\n\n", 1)[0].split())


def _isolation(mapper: Mapper[object]) -> str:
    return "Dossier (RLS)" if "tenant_id" in table_of(mapper).columns else "Plateforme"


def _references(column: ColumnElement[object]) -> str:
    targets = sorted({f"{fk.column.table.name}.{fk.column.name}" for fk in column.foreign_keys})
    return ", ".join(f"`{t}`" for t in targets)


def _cell(text: str) -> str:
    return text.replace("|", "\\|")


def render_markdown() -> str:
    items = mappers()
    lines = [
        "# Catalogue des données",
        "",
        "> Fichier généré depuis les modèles SQLAlchemy (`apps/api/src/kora/db/catalogue.py`, "
        "`make data-catalogue`). Ne pas modifier à la main.",
        "",
        f"{len(items)} tables. Isolation « Dossier (RLS) » : la table porte `tenant_id`, "
        "filtrée par l'application et par une politique RLS PostgreSQL (FORCE), vérifiée par "
        "`test_toute_table_avec_tenant_id_est_sous_rls`. « Plateforme » : table hors dossier, "
        "accédée par des services testés. Montants : entiers en unités mineures (`BIGINT`).",
        "",
        "## Vue d'ensemble",
        "",
        "| Table | Domaine | Isolation | Description |",
        "|---|---|---|---|",
    ]
    lines += [
        f"| [`{table_of(m).name}`](#{table_of(m).name}) | {_domain(m)} | {_isolation(m)} | "
        f"{_cell(description(m))} |"
        for m in items
    ]
    current = ""
    for mapper in items:
        domain = _domain(mapper)
        if domain != current:
            lines += ["", f"## Domaine `{domain}`"]
            current = domain
        table = table_of(mapper)
        lines += [
            "",
            f'### <a id="{table.name}"></a>`{table.name}`',
            "",
            f"Modèle `{mapper.class_.__name__}` — {_isolation(mapper)}. "
            f"{_cell(description(mapper))}",
            "",
            "| Colonne | Type | Nul | Référence |",
            "|---|---|:-:|---|",
        ]
        for column in table.columns:
            kind = column.type.compile(dialect=_DIALECT)
            nullable = "oui" if column.nullable else "non"
            lines.append(f"| `{column.name}` | {kind} | {nullable} | {_references(column)} |")
    lines.append("")
    return "\n".join(lines)
