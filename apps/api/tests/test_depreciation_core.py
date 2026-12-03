import pytest

from kora.accounting.depreciation import linear_schedule


@pytest.mark.parametrize(
    ("cost", "residual", "periods", "expected"),
    [(100, 0, 3, (34, 33, 33)), (100, 10, 3, (30, 30, 30)), (0, 0, 2, (0, 0))],
)
def test_linear_schedule(
    cost: int, residual: int, periods: int, expected: tuple[int, ...]
) -> None:
    result = linear_schedule(cost=cost, residual=residual, periods=periods)
    assert result == expected
    assert sum(result) == cost - residual


@pytest.mark.parametrize(
    ("cost", "residual", "periods"), [(10, 11, 1), (-1, 0, 1), (10, 0, 0), (10, 0, 1201)]
)
def test_invalid_schedule(cost: int, residual: int, periods: int) -> None:
    with pytest.raises(ValueError, match="Paramètres"):
        linear_schedule(cost=cost, residual=residual, periods=periods)


def test_boolean_is_not_amount() -> None:
    with pytest.raises(ValueError, match="entiers"):
        linear_schedule(cost=True, residual=0, periods=1)
