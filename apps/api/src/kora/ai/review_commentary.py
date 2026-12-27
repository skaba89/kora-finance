"""Revue commentée du dossier (lot 7E).

Module pur (aucune base, aucun réseau). L'IA commente les constats de la revue
automatique L5a (`kora.accounting.review`) : elle les **hiérarchise** et propose, pour
chacun, une explication et une démarche de vérification en langage simple.

Elle ne reçoit que des **codes de règle, leur gravité et leur nombre**, avec la période
et les seuils : aucun libellé d'écriture, aucun nom de tiers, aucun montant. Elle n'écrit
**aucun chiffre** : tout texte contenant un chiffre est refusé, les nombres affichés à
côté du commentaire viennent de Kora. Rien n'est corrigé ni modifié : ce sont des pistes
à vérifier par une personne.

À valider par un expert-comptable guinéen : les règles de la revue et leurs seuils
(voir `accounting/review.py`).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Any

from pydantic import BaseModel, Field

MAX_SUMMARY = 800
MAX_COMMENT = 500
MAX_ACTION = 300
_DIGIT = re.compile(r"\d")

# Description des règles L5a, telle que l'IA la reçoit. Les clés sont les valeurs de
# `kora.accounting.review.Rule` (vérifié par un test : ce paquet n'importe rien de la
# comptabilité).
# Descriptions envoyées au modèle : AUCUN chiffre (ni numéro de compte), car toute réponse
# contenant un chiffre est rejetée (`figures_in_text`) et un modèle recopie volontiers ces
# descriptions (qualification qwen3 du 27-12 : 4 commentaires sur 4 rejetés pour « (57) »,
# « (40, hors avances 409) »). Vérifié par un test.
RULES: dict[str, str] = {
    "duplicate_entries": (
        "Groupes d'écritures validées probablement saisies deux fois : même journal, même "
        "montant, et même date et même libellé, ou même référence."
    ),
    "cash_credit_balance": (
        "Comptes de caisse créditeurs à la date de fin : une caisse ne peut pas contenir "
        "moins que rien."
    ),
    "supplier_debit_balance": (
        "Comptes fournisseurs (hors avances versées) débiteurs : règlement en double ou mal "
        "imputé, ou avance à reclasser."
    ),
    "customer_credit_balance": (
        "Comptes clients (hors avances reçues) créditeurs : encaissement en double ou "
        "mal imputé, ou avance reçue à reclasser."
    ),
    "old_drafts": "Brouillons anciens jamais validés.",
    "missing_attachment": "Écritures validées sans pièce justificative jointe.",
    "unusual_amount": (
        "Écritures dont le montant dépasse largement le montant habituel de leur journal."
    ),
}


class CommentaryItem(BaseModel):
    rule: str = Field(description="Code de la règle commentée (l'un des codes fournis).")
    comment: str = Field(
        description="Ce que ce constat signifie probablement et pourquoi il compte, sans chiffre."
    )
    action: str = Field(description="Démarche de vérification concrète, sans chiffre.")


class ReviewCommentary(BaseModel):
    """Schéma imposé à la réponse de l'IA (sortie structurée)."""

    summary: str = Field(
        description="Synthèse de deux à quatre phrases : état général et priorité, sans chiffre."
    )
    items: list[CommentaryItem] = Field(
        description="Un élément par constat, du plus prioritaire au moins prioritaire."
    )


@dataclass(frozen=True)
class FindingSummary:
    rule: str
    severity: str
    count: int


@dataclass(frozen=True)
class ReviewContext:
    date_from: date
    date_to: date
    fiscal_year_closed: bool
    draft_age_days: int
    outlier_factor: int
    findings: list[FindingSummary]

    def as_json(self) -> dict[str, Any]:
        return {
            "date_from": self.date_from.isoformat(),
            "date_to": self.date_to.isoformat(),
            "fiscal_year_closed": self.fiscal_year_closed,
            "draft_age_days": self.draft_age_days,
            "outlier_factor": self.outlier_factor,
            "findings": [
                {"rule": f.rule, "severity": f.severity, "count": f.count} for f in self.findings
            ],
        }

    @classmethod
    def of(cls, data: dict[str, Any]) -> ReviewContext:
        return cls(
            date_from=date.fromisoformat(data["date_from"]),
            date_to=date.fromisoformat(data["date_to"]),
            fiscal_year_closed=bool(data["fiscal_year_closed"]),
            draft_age_days=int(data["draft_age_days"]),
            outlier_factor=int(data["outlier_factor"]),
            findings=[
                FindingSummary(str(f["rule"]), str(f["severity"]), int(f["count"]))
                for f in data["findings"]
            ],
        )


SYSTEM = """Tu assistes le dirigeant d'une PME guinéenne et son comptable (SYSCOHADA révisé).
Le logiciel a passé la comptabilité de la période au crible de règles fixes ; tu reçois
seulement la liste des constats (code de règle, gravité, nombre). Tu ne vois aucune
écriture, aucun nom, aucun montant.

Ta mission : expliquer ces constats en langage simple et dire par quoi commencer.

Règles :
- Commente uniquement les codes de règle fournis, chacun une seule fois, du plus
  prioritaire au moins prioritaire. Tiens compte de la gravité indiquée, puis du risque
  pour des comptes fiables (une caisse créditrice ou des doublons faussent les soldes ;
  une pièce manquante gêne un contrôle).
- N'écris AUCUN chiffre, ni nombre, ni date, ni montant, ni numéro de compte : le logiciel
  affiche lui-même les nombres à côté de ton texte. Écris « plusieurs », « la caisse »,
  « les comptes fournisseurs ».
- Ce sont des pistes à vérifier, pas des erreurs avérées : reste prudent (« souvent »,
  « peut-être »). Ne promets aucune correction automatique et n'invente aucune règle
  fiscale ; pour un doute de fond, renvoie vers l'expert-comptable.
- Démarche : des gestes concrets dans le logiciel (ouvrir le grand livre du compte,
  comparer avec le relevé, joindre la pièce, valider ou supprimer le brouillon,
  contre-passer une écriture en double).
- Français clair, phrases courtes, sans jargon inutile."""


def user_prompt(context: ReviewContext) -> str:
    lines = "\n".join(
        f"- {f.rule} (gravité : {f.severity}, nombre : {f.count}) : {RULES.get(f.rule, '')}"
        for f in context.findings
    )
    state = "clôturé" if context.fiscal_year_closed else "en cours"
    return (
        f"Période revue : du {context.date_from.isoformat()} au {context.date_to.isoformat()} "
        f"(exercice {state}).\n"
        f"Seuils : brouillons de plus de {context.draft_age_days} jours ; montants dépassant "
        f"{context.outlier_factor} fois la médiane du journal.\n\n"
        f"Constats :\n{lines}"
    )


class CommentaryRejected(Exception):  # noqa: N818  (motif métier, pas une erreur technique)
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _clean(text: str, limit: int) -> str:
    return " ".join(text.split())[:limit]


def check_commentary(value: ReviewCommentary, *, rules: list[str]) -> dict[str, Any]:
    """Contrôle déterministe du commentaire. Lève `CommentaryRejected(code)` ; codes :
    empty, unknown_rule, duplicate_rule, figures_in_text."""
    summary = _clean(value.summary, MAX_SUMMARY)
    if not summary:
        raise CommentaryRejected("empty")
    items: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in value.items:
        if item.rule not in rules:
            raise CommentaryRejected("unknown_rule")
        if item.rule in seen:
            raise CommentaryRejected("duplicate_rule")
        seen.add(item.rule)
        comment = _clean(item.comment, MAX_COMMENT)
        action = _clean(item.action, MAX_ACTION)
        if not comment:
            raise CommentaryRejected("empty")
        items.append({"rule": item.rule, "comment": comment, "action": action})
    texts = [summary, *(i["comment"] for i in items), *(i["action"] for i in items)]
    if any(_DIGIT.search(t) for t in texts):
        raise CommentaryRejected("figures_in_text")
    return {"summary": summary, "items": items}
