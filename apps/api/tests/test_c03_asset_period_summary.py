import pytest

from kora.accounting.asset_period_summary import summarize_asset_period


@pytest.mark.parametrize(
    ("completed", "accumulated", "carrying", "remaining"),
    [(0, 0, 101, 100), (1, 34, 67, 66), (2, 67, 34, 33), (3, 100, 1, 0)],
)
def test_period_summary(completed: int, accumulated: int, carrying: int, remaining: int) -> None:
    result = summarize_asset_period(cost=101, residual=1, periods=3, completed_periods=completed)
    assert result.accumulated == accumulated
    assert result.carrying_amount == carrying
    assert result.remaining_depreciation == remaining
    assert result.carrying_amount == remaining + 1


@pytest.mark.parametrize("completed", [-1, 4])
def test_invalid_period(completed: int) -> None:
    with pytest.raises(ValueError, match="Nombre de périodes écoulées invalide"):
        summarize_asset_period(cost=101, residual=1, periods=3, completed_periods=completed)
