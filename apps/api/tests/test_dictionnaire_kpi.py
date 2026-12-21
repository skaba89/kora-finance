"""Dictionnaire des KPI vérifié contre le code (P06).

`docs/DICTIONNAIRE_KPI.md` est écrit à la main. Ces tests empêchent qu'il dérive :
- chaque fichier source cité existe ;
- chaque route citée existe dans l'API ;
- sur une ligne qui cite une route et une permission, la route exige bien cette
  permission (dépendance `require(...)`) ;
- le catalogue fermé des questions IA est exactement l'énumération `Metric`.
Un indicateur renommé, une route déplacée ou une permission changée sans mise à
jour du dictionnaire fait échouer la CI.
"""

import re
from collections.abc import Iterator
from pathlib import Path

from fastapi.routing import APIRoute

from kora.ai.questions import Metric
from kora.api.v1 import ROUTERS
from kora.tenancy.permissions import Permission

ROOT = Path(__file__).resolve().parents[3]
DICTIONNAIRE = ROOT / "docs" / "DICTIONNAIRE_KPI.md"
SOURCES = [
    ROOT / "apps" / "api" / "src" / "kora",
    ROOT / "apps" / "web" / "src",
    ROOT / "apps" / "api" / "src" / "kora" / "accounting" / "data",
]
COMPANY = "/companies/{company_id}"

FICHIER = re.compile(r"`((?:apps/[\w./-]+|[\w-]+/[\w./-]+|[\w-]+)\.(?:py|ts|csv))`")
ROUTE = re.compile(r"`(?:GET|POST|PUT|PATCH|DELETE) (/[\w{}/-]+)`")
PERMISSION = re.compile(r"`([a-z_]+:[a-z_]+)`")
CODE = re.compile(r"^\| `([A-Z_]+)`(?: / `([A-Z_]+)`)? \|", re.MULTILINE)


def _texte() -> str:
    return DICTIONNAIRE.read_text(encoding="utf-8")


def _routes() -> dict[str, APIRoute]:
    return {
        route.path: route
        for router in ROUTERS
        for route in router.routes
        if isinstance(route, APIRoute)
    }


def _normalise(path: str) -> str:
    """`/companies/{id}/x` et `/x` désignent la même route du dossier."""
    path = re.sub(r"^/companies/\{[a-z_]+\}", "", path)
    return COMPANY + path


def _permissions_requises(route: APIRoute) -> set[str]:
    found: set[str] = set()

    def walk(dependant: object) -> Iterator[None]:
        for sub in getattr(dependant, "dependencies", []):
            name = getattr(sub.call, "__name__", "")
            if name.startswith("require_"):
                found.add(name.removeprefix("require_"))
            yield from walk(sub)

    for _ in walk(route.dependant):
        pass
    return found


def test_fichiers_sources_cites_existent() -> None:
    cites = set(FICHIER.findall(_texte()))
    assert cites, "aucun fichier source cité : expression à revoir"
    manquants = sorted(
        nom
        for nom in cites
        if not (ROOT / nom).is_file() and not any((base / nom).is_file() for base in SOURCES)
    )
    assert manquants == [], f"fichiers cités introuvables : {manquants}"


def test_routes_citees_existent() -> None:
    routes = _routes()
    cites = {_normalise(path) for path in ROUTE.findall(_texte())}
    assert len(cites) >= 10, "trop peu de routes reconnues : expression à revoir"
    manquantes = sorted(path for path in cites if path not in routes)
    assert manquantes == [], f"routes citées absentes de l'API : {manquantes}"


def test_permissions_citees_sont_celles_des_routes() -> None:
    routes = _routes()
    connues = {permission.value for permission in Permission}
    verifiees = 0
    for ligne in _texte().splitlines():
        permissions = set(PERMISSION.findall(ligne))
        chemins = ROUTE.findall(ligne)
        assert permissions <= connues, f"permission inconnue : {ligne}"
        if not permissions or not chemins:
            continue
        attendues = {p.replace(":", "_") for p in permissions}
        for chemin in chemins:
            requises = _permissions_requises(routes[_normalise(chemin)])
            assert requises & attendues, (
                f"{chemin} exige {requises}, le dictionnaire dit {permissions}"
            )
            verifiees += 1
    assert verifiees >= 8, "trop peu de couples route/permission vérifiés"


def test_catalogue_des_questions_egal_a_metric() -> None:
    texte = _texte()
    section = texte[texte.index("## Questions en langage naturel") :]
    codes = {code for paire in CODE.findall(section) for code in paire if code}
    assert codes == {metric.value for metric in Metric}
