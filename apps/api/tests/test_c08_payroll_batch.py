from datetime import date

import pytest

from kora.fiscal.payroll_batch import simulate_payroll_batch
from kora.fiscal.rules import NoRuleError

ON = date(2026, 12, 1)


def test_batch_reconciliation() -> None:
    result = simulate_payroll_batch((2_000_000, 15_000_000), ON)
    assert result.simulation is True
    assert len(result.slips) == 2
    assert result.gross == 17_000_000
    assert result.net == 15_238_750
    assert result.employer_cost == 18_830_000
    assert result.gross == result.net + result.employee_contributions + result.tax_withheld
    assert result.employer_cost == (
        result.gross + result.employer_contributions + result.employer_levy
    )


@pytest.mark.parametrize("salaries", [(), (-1,), (1,) * 1001])
def test_invalid_batch(salaries: tuple[int, ...]) -> None:
    with pytest.raises(ValueError):
        simulate_payroll_batch(salaries, ON)


def test_unknown_period() -> None:
    with pytest.raises(NoRuleError):
        simulate_payroll_batch((2_000_000,), date(2025, 12, 1))
