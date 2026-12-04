"""Invariants de conservation des unités monétaires."""

from hypothesis import given
from hypothesis import strategies as st

from kora.accounting.analytic_allocation import allocate_amount


@given(
    amount=st.integers(min_value=-(10**18), max_value=10**18),
    weights=st.lists(st.integers(min_value=1, max_value=10000), min_size=1, max_size=30),
)
def test_ventilation_conserve_montant(amount: int, weights: list[int]) -> None:
    result = allocate_amount(amount, weights)
    assert len(result) == len(weights)
    assert sum(result) == amount
    assert result == allocate_amount(amount, weights)
    assert allocate_amount(-amount, weights) == tuple(-value for value in result)
    total = sum(weights)
    for value, weight in zip(result, weights, strict=True):
        assert abs(value * total - amount * weight) < total


@given(amount=st.integers(min_value=-(10**18), max_value=10**18))
def test_poids_nuls(amount: int) -> None:
    assert allocate_amount(amount, (0, 1, 0)) == (0, amount, 0)
