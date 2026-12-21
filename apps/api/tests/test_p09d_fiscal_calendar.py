"""P09-D : calendrier, dossiers préparatoires et revue humaine (purs + API)."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest

from kora.fiscal.calendar import calendar_for_month
from kora.fiscal.preparation import preparation_packs
from kora.fiscal.review import require_reviewed_rules, review_statuses
from kora.fiscal.rules import RULES, RuleNotUsableError, RuleStatus

ON = date(2026, 12, 1)


def test_rts_due_date_is_15th_of_following_month() -> None:
    obligations = calendar_for_month(2026, 11)
    rts = next(o for o in obligations if o.code == "RTS_VERSEMENT")
    assert rts.period_start == date(2026, 11, 1)
    assert rts.period_end == date(2026, 11, 30)
    assert rts.due_date == date(2026, 12, 15)
    assert rts.deadline_sourced is True
    assert rts.preparation_only is True
    assert "art. 72" in rts.legal_basis


def test_rts_december_rolls_to_january() -> None:
    rts = next(o for o in calendar_for_month(2026, 12) if o.code == "RTS_VERSEMENT")
    assert rts.due_date == date(2027, 1, 15)


def test_tva_and_vf_have_no_invented_due_date() -> None:
    obligations = calendar_for_month(2026, 12)
    for code in ("TVA_RAPPEL", "VF_RAPPEL"):
        item = next(o for o in obligations if o.code == code)
        assert item.due_date is None
        assert item.deadline_sourced is False


def test_invalid_month_refused() -> None:
    with pytest.raises(ValueError, match="Mois"):
        calendar_for_month(2026, 0)


def test_preparation_packs_blocked_without_human_review() -> None:
    packs = preparation_packs(ON)
    assert packs
    assert all(p.preparation_only for p in packs)
    assert all(p.emission_blocked for p in packs)
    tva = next(p for p in packs if p.code == "TVA")
    assert "TVA_TAUX_NORMAL" in tva.blockers
    social = next(p for p in packs if p.code == "BULLETIN_SOCIAL")
    assert "CNSS_BRANCHES" not in social.rule_codes


def test_review_statuses_mark_documentary_source_as_not_approval() -> None:
    reviews = review_statuses(ON)
    assert reviews
    assert all(r.documentary_source_is_not_approval for r in reviews)
    assert all(not r.reviewed_for_emission for r in reviews)
    unverified = next(r for r in reviews if r.status is RuleStatus.UNVERIFIED)
    assert unverified.code == "CNSS_BRANCHES"
    assert unverified.blocker_reason is not None


def test_fixture_review_unblocks_only_that_rule() -> None:
    rules = tuple(
        replace(rule, validated_by="Expert-comptable de test")
        if rule.code == "TVA_TAUX_NORMAL"
        else rule
        for rule in RULES
    )
    selected = require_reviewed_rules(("TVA_TAUX_NORMAL",), ON, rules=rules)
    assert selected[0].validated_by == "Expert-comptable de test"
    statuses = review_statuses(ON, rules=rules)
    tva = next(s for s in statuses if s.code == "TVA_TAUX_NORMAL")
    assert tva.reviewed_for_emission is True
    packs = preparation_packs(ON, rules=rules)
    tva_pack = next(p for p in packs if p.code == "TVA")
    assert "TVA_TAUX_NORMAL" not in tva_pack.blockers
    assert "TVA_TAUX_ZERO" in tva_pack.blockers
    assert tva_pack.emission_blocked is True


def test_unverified_never_approved_even_with_validated_by() -> None:
    rules = tuple(
        replace(rule, validated_by="X") if rule.code == "CNSS_BRANCHES" else rule for rule in RULES
    )
    with pytest.raises(RuleNotUsableError, match="CNSS_BRANCHES"):
        require_reviewed_rules(("CNSS_BRANCHES",), ON, rules=rules)
