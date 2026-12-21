"""Messages de relance rédigés par l'IA (lot 7F2).

Module pur (aucune base, aucun réseau). Pour chaque facture échue, l'IA rédige le
paragraphe personnalisé d'une relance, adapté à son **niveau** (première, deuxième…
relance) et à l'**ancienneté du retard**. Elle ne reçoit rien d'autre : ni nom de
client, ni numéro, ni montant, ni date.

Son texte ne contient **aucun chiffre** ; il peut citer trois champs que Kora remplit
lui-même : ``{client}``, ``{facture}`` et ``{echeance}``. Tout autre champ entre
accolades est refusé, comme toute menace (pénalité, procédure, huissier…) : le message
peut partir sans relecture avec une relance automatique (7F3), qui n'en promet aucune.
Hors de ce cas, une personne le relit et clique « Relancer » (circuit 4D, inchangé).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from pydantic import BaseModel, Field

MAX_INVOICES = 50
MAX_MESSAGE = 800
PLACEHOLDERS = ("client", "facture", "echeance")
_DIGIT = re.compile(r"\d")
_FIELD = re.compile(r"\{([^{}]*)\}")
# Menaces et procédures : jamais dans un message, relu ou non (aucune n'est prévue par
# le dossier). Recherche sur le texte sans accents ni majuscules.
_THREATS = re.compile(
    r"penalit|huissier|tribunal|justice|judiciaire|poursuite|contentieux|avocat"
    r"|mise en demeure|interets de retard|recouvrement force|sanction|plainte"
)


class DraftItem(BaseModel):
    ref: int = Field(description="Référence de la facture dans la liste fournie.")
    message: str = Field(
        description="Paragraphe de relance, sans chiffre ; champs permis : {client}, "
        "{facture}, {echeance}."
    )


class ReminderDrafts(BaseModel):
    """Schéma imposé à la réponse de l'IA (sortie structurée)."""

    items: list[DraftItem] = Field(description="Un message par facture de la liste.")


@dataclass(frozen=True)
class ReminderCase:
    ref: int
    level: int
    days_late: int


def lateness(days: int) -> str:
    """Ancienneté du retard en mots : l'IA ne reçoit pas le nombre exact de jours."""
    if days <= 15:
        return "retard récent (moins de deux semaines)"
    if days <= 45:
        return "retard d'environ un mois"
    if days <= 90:
        return "retard de deux à trois mois"
    return "retard ancien (plus de trois mois)"


SYSTEM = """Tu rédiges, pour une PME guinéenne, le paragraphe personnalisé d'une relance
de facture impayée envoyée par email à un client. Le logiciel ajoute lui-même l'objet,
la formule d'appel, le montant, le numéro et la signature.

Règles :
- Un message par facture de la liste, en français, courtois et professionnel, de deux
  à quatre phrases. Le ton se raffermit avec le niveau de relance et l'ancienneté du
  retard, sans jamais menacer ni évoquer de pénalité ou de procédure non précisée.
- N'écris AUCUN chiffre, ni montant, ni date, ni numéro. Pour les citer, utilise
  uniquement ces champs, que le logiciel remplira : {client} (nom du client),
  {facture} (référence de la facture), {echeance} (date d'échéance). Aucun autre champ
  entre accolades.
- Propose un geste simple : régler, ou signaler un paiement déjà effectué, ou
  contacter l'entreprise en cas de difficulté.
- Pas de formule d'appel ni de signature."""


def user_prompt(cases: list[ReminderCase]) -> str:
    lines = "\n".join(
        f"- ref {c.ref} : relance de niveau {c.level}, {lateness(c.days_late)}"
        for c in cases[:MAX_INVOICES]
    )
    return f"Factures à relancer :\n{lines}"


class DraftRejected(Exception):  # noqa: N818  (motif métier, pas une erreur technique)
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _check_message(text: str) -> str:
    message = " ".join(text.split())[:MAX_MESSAGE]
    if not message:
        raise DraftRejected("empty")
    if any(field not in PLACEHOLDERS for field in _FIELD.findall(message)):
        raise DraftRejected("unknown_field")
    if _DIGIT.search(message):
        raise DraftRejected("figures_in_text")
    if _THREATS.search(_plain(message)):
        raise DraftRejected("threat_in_text")
    return message


def _plain(text: str) -> str:
    """Minuscules sans accents : « Pénalités » et « penalites » se valent."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def check_drafts(value: ReminderDrafts, *, refs: list[int]) -> dict[int, str]:
    """Contrôle déterministe. Un message invalide est écarté seul (les autres restent
    utilisables) ; une référence inconnue ou répétée invalide toute la réponse.
    Lève `DraftRejected(code)` : unknown_ref, duplicate_ref."""
    kept: dict[int, str] = {}
    seen: set[int] = set()
    for item in value.items:
        if item.ref not in refs:
            raise DraftRejected("unknown_ref")
        if item.ref in seen:
            raise DraftRejected("duplicate_ref")
        seen.add(item.ref)
        try:
            kept[item.ref] = _check_message(item.message)
        except DraftRejected:
            continue
    return kept


def fill(template: str, *, client: str, facture: str, echeance: str) -> str:
    """Remplit les champs avec les valeurs de Kora (remplacement littéral, sans
    interprétation du texte)."""
    values = {"client": client, "facture": facture, "echeance": echeance}
    return _FIELD.sub(lambda m: values.get(m.group(1), m.group(0)), template)
