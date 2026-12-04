import pytest

from kora.accounting.asset_schedule import AssetPeriod, asset_schedule


def test_schedule_preserves_residual() -> None:
    assert asset_schedule(cost=110, residual=10, periods=3) == (
        AssetPeriod(1, 34, 34, 76),
        AssetPeriod(2, 33, 67, 43),
        AssetPeriod(3, 33, 100, 10),
    )


def test_fully_residual_asset() -> None:
    assert asset_schedule(cost=50, residual=50, periods=1) == (AssetPeriod(1, 0, 0, 50),)


def test_invalid_asset() -> None:
    with pytest.raises(ValueError, match="Paramètres"):
        asset_schedule(cost=10, residual=20, periods=1)
