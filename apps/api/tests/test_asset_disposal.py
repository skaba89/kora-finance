"""Calculs purs de proposition de cession (P18) — aucune base, aucune écriture."""

import pytest

from kora.accounting.asset_disposal import DisposalKind, LineRole, propose_disposal


def test_cession_apres_deux_periodes_equilibree() -> None:
    # coût 110, résiduelle 10, 3 périodes → 34, 33, 33 ; après 2 : cumul 67, VNA 43
    proposal = propose_disposal(
        cost=110,
        residual=10,
        periods=3,
        completed_periods=2,
        proceeds=50,
        kind=DisposalKind.CURRENT,
    )
    assert proposal.accumulated_depreciation == 67
    assert proposal.carrying_amount == 43
    assert proposal.result_amount == 7  # 50 - 43
    assert proposal.posting_disabled is True
    assert sum(line.debit for line in proposal.lines) == sum(line.credit for line in proposal.lines)
    by_role = {line.role: line for line in proposal.lines}
    assert by_role[LineRole.COUNTERPARTY].debit == 50
    assert by_role[LineRole.PROCEEDS].credit == 50
    assert by_role[LineRole.ACCUMULATED].debit == 67
    assert by_role[LineRole.CARRYING].debit == 43
    assert by_role[LineRole.GROSS].credit == 110
    assert by_role[LineRole.PROCEEDS].suggested_accounts == ("754",)
    assert by_role[LineRole.CARRYING].suggested_accounts == ("654",)
    assert any("expert-comptable guinéen" in w for w in proposal.warnings)


def test_cession_hao_suggere_81_82() -> None:
    proposal = propose_disposal(
        cost=100,
        residual=0,
        periods=2,
        completed_periods=0,
        proceeds=0,
        kind=DisposalKind.HAO,
    )
    assert proposal.carrying_amount == 100
    assert proposal.result_amount == -100
    by_role = {line.role: line for line in proposal.lines}
    assert "81" in by_role[LineRole.CARRYING].suggested_accounts
    assert "82" in by_role[LineRole.PROCEEDS].suggested_accounts


def test_periodes_ecoulees_invalides() -> None:
    with pytest.raises(ValueError, match="périodes"):
        propose_disposal(cost=100, residual=0, periods=5, completed_periods=6, proceeds=1)


def test_produit_hors_borne() -> None:
    with pytest.raises(ValueError, match="borne"):
        propose_disposal(cost=100, residual=0, periods=1, completed_periods=0, proceeds=-1)
