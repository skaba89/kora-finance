from hypothesis import given
from hypothesis import strategies as st

from kora.accounting.asset_schedule import asset_schedule


@given(
    residual=st.integers(min_value=0, max_value=10**12),
    depreciable=st.integers(min_value=0, max_value=10**12),
    periods=st.integers(min_value=1, max_value=60),
)
def test_schedule_reconciles_cost(residual: int, depreciable: int, periods: int) -> None:
    cost = residual + depreciable
    rows = asset_schedule(cost=cost, residual=residual, periods=periods)
    assert len(rows) == periods
    assert sum(row.expense for row in rows) == depreciable
    assert rows[-1].carrying_amount == residual
    accumulated = 0
    for index, row in enumerate(rows, start=1):
        accumulated += row.expense
        assert row.period == index
        assert row.expense >= 0
        assert row.accumulated == accumulated
        assert row.carrying_amount == cost - accumulated
