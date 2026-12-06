from datetime import date, timedelta
from uuid import UUID

import pytest

from kora.cashflow.assumptions import Scenario
from kora.cashflow.engine import (
    AccountHolding,
    DatedFlow,
    ForecastSettingsInput,
    MonthlyHistory,
    compute_forecast,
)


@pytest.mark.parametrize("scenario", list(Scenario))
def test_committed_cashflow_reconciles_without_history(scenario: Scenario) -> None:
    day = date(2028, 2, 27)
    account = UUID(int=1)
    opening = 9_000_000_000_001
    result = compute_forecast(
        as_of=day,
        horizon_days=30,
        scenario=scenario,
        holdings=[AccountHolding(account, "521", "Banque", opening)],
        committed_flows=[
            DatedFlow(day + timedelta(days=1), account, 123_456_789),
            DatedFlow(day + timedelta(days=2), account, -987_654_321),
            DatedFlow(day + timedelta(days=30), account, 1),
        ],
        history=MonthlyHistory(()),
        settings=ForecastSettingsInput(),
    )
    balance = opening
    for index, projection in enumerate(result.days, start=1):
        assert projection.flow_date == day + timedelta(days=index)
        assert projection.estimated_inflow_minor == 0
        assert projection.estimated_outflow_minor == 0
        balance += projection.inflow_minor - projection.outflow_minor
        assert projection.balance_minor == balance
    assert balance == opening + 123_456_789 - 987_654_321 + 1
    assert result.accounts[0].projected_minor == balance
