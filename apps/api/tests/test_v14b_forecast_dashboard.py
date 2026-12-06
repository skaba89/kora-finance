from collections.abc import Callable

from fastapi.testclient import TestClient

from tests.conftest import CompanyFixture
from tests.ledger_helpers import Ledger
from tests.test_cashflow import BASE_AS_OF, _forecast, _seed_forecast_data
from tests.test_dashboard import dashboard


def test_forecast_opening_matches_dashboard(
    client: TestClient, make_company: Callable[..., CompanyFixture]
) -> None:
    ledger = Ledger(client, make_company())
    _seed_forecast_data(ledger)
    observed = dashboard(ledger, BASE_AS_OF)
    for scenario in ("NEUTRE", "OPTIMISTE", "PRUDENT"):
        forecast = _forecast(client, ledger, scenario=scenario)
        assert forecast["opening_total"] == observed["treasury_total"] == "4500000"
        assert sum(int(account["opening"]) for account in forecast["accounts"]) == 4500000
