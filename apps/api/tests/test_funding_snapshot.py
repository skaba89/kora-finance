from datetime import date
from fractions import Fraction

import pytest

from kora.accounting.funding_snapshot import from_statements
from kora.accounting.statements import Amounts, Statements
from kora.models.organization import FiscalYear


def _snapshot() -> Statements:
    year = FiscalYear(start_date=date(2026, 1, 1), end_date=date(2026, 12, 31))
    values = {
        "BK": Amounts(100),
        "BT": Amounts(50),
        "DP": Amounts(40),
        "DT": Amounts(10),
        "BZ": Amounts(200),
        "DZ": Amounts(200),
        "XB": Amounts(100),
        "XI": Amounts(-10),
    }
    return Statements(year, year.end_date, values)


def test_funding_indicators() -> None:
    result = from_statements(_snapshot())
    assert result.liquidity == Fraction(3)
    assert result.net_current_assets == 100
    assert result.net_margin == Fraction(-1, 10)


def test_undefined_ratios() -> None:
    snapshot = _snapshot()
    for code in ("DP", "DT", "XB"):
        snapshot.values[code] = Amounts()
    result = from_statements(snapshot)
    assert result.liquidity is None
    assert result.net_margin is None


def test_incomplete_statements() -> None:
    snapshot = _snapshot()
    snapshot.unmapped.append("999")
    with pytest.raises(ValueError, match="incomplets"):
        from_statements(snapshot)
