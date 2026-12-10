from dataclasses import replace
from datetime import date

import pytest

from kora.fiscal.review import require_reviewed_rules
from kora.fiscal.rules import RULES, RuleNotUsableError

ON = date(2026, 12, 1)


def test_documentary_source_is_not_approval() -> None:
    with pytest.raises(RuleNotUsableError, match="TVA_TAUX_NORMAL"):
        require_reviewed_rules(("TVA_TAUX_NORMAL",), ON)


def test_explicit_review_of_fixture_rule() -> None:
    rules = tuple(
        replace(rule, validated_by="Validateur de test")
        if rule.code == "TVA_TAUX_NORMAL"
        else rule
        for rule in RULES
    )
    selected = require_reviewed_rules(("TVA_TAUX_NORMAL",), ON, rules=rules)
    assert selected[0].validated_by == "Validateur de test"
    assert all(rule.validated_by is None for rule in RULES)


def test_empty_review_refused() -> None:
    with pytest.raises(ValueError, match="vide ou dupliquée"):
        require_reviewed_rules((), ON)
