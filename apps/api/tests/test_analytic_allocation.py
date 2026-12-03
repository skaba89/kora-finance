import pytest

from kora.accounting.analytic_allocation import allocate_amount


@pytest.mark.parametrize(
    ("amount", "weights", "expected"),
    [
        (100, (1, 1, 1), (34, 33, 33)),
        (-100, (1, 1, 1), (-34, -33, -33)),
        (7, (0, 3, 1), (0, 5, 2)),
        (0, (1, 2), (0, 0)),
    ],
)
def test_allocation(amount: int, weights: tuple[int, ...], expected: tuple[int, ...]) -> None:
    result = allocate_amount(amount, weights)
    assert result == expected
    assert sum(result) == amount


@pytest.mark.parametrize("weights", [(), (0, 0), (1, -1), (True, 1)])
def test_invalid_weights(weights: tuple[int, ...]) -> None:
    with pytest.raises(ValueError, match=r"Poids|Somme"):
        allocate_amount(10, weights)


def test_invalid_amount() -> None:
    with pytest.raises(ValueError, match="Montant"):
        allocate_amount(True, (1,))
