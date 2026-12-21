"""Dossiers préparatoires de déclaration — lecture seule, sans montant inventé.

Chaque pack liste les règles nécessaires et indique si une émission future serait
bloquée faute de validation humaine explicite (`validated_by`). Aucune écriture
comptable, aucun dépôt, aucune certification.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from kora.fiscal.review import review_statuses
from kora.fiscal.rules import RULES, FiscalRule, RuleStatus


class PeriodKind(StrEnum):
    MONTH = "month"
    YEAR = "year"
    ON_DEMAND = "on_demand"


@dataclass(frozen=True)
class PreparationPack:
    code: str
    label: str
    period_kind: PeriodKind
    rule_codes: tuple[str, ...]
    emission_blocked: bool
    blockers: tuple[str, ...]
    notes: str
    preparation_only: bool = True


_PACKS: tuple[tuple[str, str, PeriodKind, tuple[str, ...], str], ...] = (
    (
        "RTS_MENSUEL",
        "Retenue sur traitements et salaires — dossier mensuel",
        PeriodKind.MONTH,
        ("RTS_BAREME",),
        "Prépare le dossier RTS. Échéance de versement : voir calendrier (art. 72). "
        "Aucun montant n'est calculé ici.",
    ),
    (
        "VF_MENSUEL",
        "Versement forfaitaire sur les salaires — dossier préparatoire",
        PeriodKind.MONTH,
        ("VF_TAUX",),
        "Assiette documentée (art. 201) ; délai de versement non sourcé. Préparation uniquement.",
    ),
    (
        "BULLETIN_SOCIAL",
        "Charges sociales salariales / patronales — préparation",
        PeriodKind.MONTH,
        ("CNSS_SALARIE", "CNSS_EMPLOYEUR", "CNSS_PLAFOND"),
        "Sources CNSS secondaires : simulation seulement tant que non confirmées. "
        "CNSS_BRANCHES (non vérifiée) est exclue volontairement.",
    ),
    (
        "TVA",
        "TVA — dossier préparatoire",
        PeriodKind.ON_DEMAND,
        ("TVA_TAUX_NORMAL", "TVA_TAUX_ZERO"),
        "Taux versionnés (art. 373). Calendrier déclaratif non relevé — pas de date inventée.",
    ),
    (
        "IS",
        "Impôt sur les sociétés — dossier préparatoire",
        PeriodKind.YEAR,
        (
            "IS_TAUX_TELECOM_BANQUE_ASSURANCE_PETROLE",
            "IS_TAUX_MINIER",
            "IS_TAUX_AUTRES",
        ),
        "Catégories et taux documentés (art. 229). Échéance de paiement non relevée.",
    ),
    (
        "IMF",
        "Impôt minimum forfaitaire — dossier préparatoire",
        PeriodKind.YEAR,
        ("IMF",),
        "Assiette et bornes ME/GE (art. 244). Échéance de dépôt non relevée.",
    ),
)


def preparation_packs(
    on: date,
    *,
    rules: tuple[FiscalRule, ...] = RULES,
) -> tuple[PreparationPack, ...]:
    """Packs applicables à la date `on` (règles en vigueur), sans calcul de montant."""
    statuses = {item.code: item for item in review_statuses(on, rules=rules)}
    packs: list[PreparationPack] = []
    for code, label, kind, rule_codes, notes in _PACKS:
        applicable = tuple(
            c for c in rule_codes if any(r.code == c and r.applies_on(on) for r in rules)
        )
        if not applicable:
            continue
        blockers: list[str] = []
        for rule_code in applicable:
            st = statuses.get(rule_code)
            if st is None or not st.reviewed_for_emission or st.status is RuleStatus.UNVERIFIED:
                blockers.append(rule_code)
        packs.append(
            PreparationPack(
                code=code,
                label=label,
                period_kind=kind,
                rule_codes=applicable,
                emission_blocked=bool(blockers),
                blockers=tuple(blockers),
                notes=notes,
            )
        )
    return tuple(packs)
