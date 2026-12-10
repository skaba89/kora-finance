"""Contrôle préalable à toute future émission réglementaire.

Une source documentaire ne constitue pas une validation métier.
Ce module ne change pas les calculateurs de simulation existants.
"""

from datetime import date

from kora.fiscal.rules import RULES, FiscalRule, RuleNotUsableError, RuleStatus, rule_at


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
