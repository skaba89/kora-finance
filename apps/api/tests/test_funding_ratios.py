from fractions import Fraction

import pytest

from kora.accounting.funding_ratios import current_ratio, net_working_capital


def test_indicateurs_exacts() -> None:
    assert current_ratio(current_assets=10, current_liabilities=3) == Fraction(10, 3)
    assert current_ratio(current_assets=10, current_liabilities=0) is None
    assert net_working_capital(current_assets=3, current_liabilities=10) == -7
    assert net_working_capital(current_assets=10, current_liabilities=3) == 7


@pytest.mark.parametrize(("assets", "liabilities"), [(-1, 0), (1, -1), (True, 1), (1, True)])
def test_invalid_inputs(assets: int, liabilities: int) -> None:
    with pytest.raises(ValueError, match=r"entiers|négatifs"):
        current_ratio(current_assets=assets, current_liabilities=liabilities)
    with pytest.raises(ValueError, match=r"entiers|négatifs"):
        net_working_capital(current_assets=assets, current_liabilities=liabilities)
