"""P02 — intégrité monétaire du contrat d'API.

Règle du 2026-10-24 : les montants circulent en chaînes de chiffres (`Money`,
`SignedMoney`), car JavaScript arrondit sans prévenir au-delà de 2^53 - 1.
Relevé FINAL99 du 21-12 : 58 champs de montant hérités (ventes, achats,
échéanciers, seuils de trésorerie) étaient typés en entier JSON ; ils sont passés
en chaînes (P02b, P02c). Ce test interdit tout retour d'un montant en entier.
"""

import re
from typing import Any

from kora.main import create_app

# Noms de propriétés qui désignent un montant d'argent. Les taux en points de base
# (`*_bp`), les compteurs (`*_count`) et les totaux de pagination (`total`) n'en sont pas.
MONEY_NAME = re.compile(
    r"(^|_)(amount|amounts|ttc|ht|tax|vat|price|debit|credit|balance|floor|"
    r"outstanding|paid|billed|collected|overdue|gross|net|cost|salary)(_|$)"
)
NOT_MONEY = re.compile(r"_bp(_|$)|(_count|_days|_rate)$|^total$|^unreadable_amounts$")

# Dette héritée au 21-12 (58 champs), entièrement résorbée par P02b (ventes) et P02c
# (achats, seuils de trésorerie). Reste vide : tout montant est une chaîne.
LEGACY_INTEGER_MONEY: frozenset[str] = frozenset()


def _types(prop: dict[str, Any]) -> set[str]:
    found = {prop["type"]} if "type" in prop else set()
    for option in prop.get("anyOf", []):
        if "type" in option:
            found.add(option["type"])
    return found


def _money_fields() -> dict[str, set[str]]:
    schemas = create_app().openapi()["components"]["schemas"]
    fields: dict[str, set[str]] = {}
    for name, schema in schemas.items():
        for prop_name, prop in (schema.get("properties") or {}).items():
            looks_like_money = MONEY_NAME.search(prop_name) or prop_name.endswith("_minor")
            if looks_like_money and not NOT_MONEY.search(prop_name):
                fields[f"{name}.{prop_name}"] = _types(prop)
    return fields


def test_aucun_nouveau_montant_en_entier_json() -> None:
    integer_money = {name for name, types in _money_fields().items() if "integer" in types}
    nouveaux = sorted(integer_money - LEGACY_INTEGER_MONEY)
    assert nouveaux == [], (
        "Montants typés en entier JSON : utiliser `Money`/`SignedMoney` (chaîne de chiffres). "
        f"Champs : {nouveaux}"
    )


def test_la_dette_heritee_ne_fait_que_decroitre() -> None:
    integer_money = {name for name, types in _money_fields().items() if "integer" in types}
    migres = sorted(LEGACY_INTEGER_MONEY - integer_money)
    assert migres == [], f"Champs migrés ou supprimés : les retirer de la liste héritée : {migres}"


def test_aucun_montant_en_flottant() -> None:
    flottants = sorted(name for name, types in _money_fields().items() if "number" in types)
    assert flottants == []


def test_les_montants_sont_majoritairement_des_chaines() -> None:
    """Garde-fou sur le filtre lui-même : il doit reconnaître les montants en chaîne."""
    chaines = [name for name, types in _money_fields().items() if "string" in types]
    assert len(chaines) >= 100
