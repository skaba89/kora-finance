"""Contrôle préalable à toute future émission réglementaire.

Une source documentaire ne constitue pas une validation métier.
Ce module ne change pas les calculateurs de simulation existants.
La persistance d'une validation humaine (`validated_by`) n'est pas livrée dans
ce lot : le statut reste lu depuis le registre versionné (toujours non validé
en production tant qu'aucune validation n'est enregistrée).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from kora.fiscal.rules import RULES, FiscalRule, RuleNotUsableError, RuleStatus, rule_at


@dataclass(frozen=True)
class RuleReviewStatus:
    """État de revue humaine pour une règle en vigueur."""

    code: str
    label: str
    status: RuleStatus
    validated_by: str | None
    reviewed_for_emission: bool
    documentary_source_is_not_approval: bool
    blocker_reason: str | None


def require_reviewed_rules(
    codes: tuple[str, ...],
    on: date,
    *,
    rules: tuple[FiscalRule, ...] = RULES,
) -> tuple[FiscalRule, ...]:
    """Refuse une émission tant que chaque règle n'a pas été revue explicitement."""
    if not codes or len(set(codes)) != len(codes):
        raise ValueError("Liste de règles vide ou dupliquée.")
    selected = tuple(rule_at(code, on, rules) for code in codes)
    for rule in selected:
        if (
            rule.status is RuleStatus.UNVERIFIED
            or not rule.validated_by
            or not rule.validated_by.strip()
        ):
            raise RuleNotUsableError(f"Règle « {rule.code} » non approuvée pour émission.")
    return selected


def review_statuses(
    on: date,
    *,
    rules: tuple[FiscalRule, ...] = RULES,
) -> tuple[RuleReviewStatus, ...]:
    """Liste les règles applicables et leur aptitude à une émission future."""
    items: list[RuleReviewStatus] = []
    for rule in rules:
        if not rule.applies_on(on):
            continue
        reviewed = bool(rule.validated_by and rule.validated_by.strip())
        blocker: str | None = None
        if rule.status is RuleStatus.UNVERIFIED:
            blocker = "Statut documentaire non vérifié : jamais utilisable en émission."
        elif not reviewed:
            blocker = (
                "Source documentaire ≠ validation métier. Une validation humaine "
                "explicite (validated_by) est requise avant toute émission."
            )
        items.append(
            RuleReviewStatus(
                code=rule.code,
                label=rule.label,
                status=rule.status,
                validated_by=rule.validated_by,
                reviewed_for_emission=reviewed and rule.status is not RuleStatus.UNVERIFIED,
                documentary_source_is_not_approval=True,
                blocker_reason=blocker,
            )
        )
    return tuple(items)
