from collections.abc import Callable

from fastapi.testclient import TestClient

from tests.conftest import CompanyFixture
from tests.ledger_helpers import Ledger
from tests.test_dashboard import dashboard


def test_dashboard_reconciles_revenue_refund_and_collection(
    client: TestClient, make_company: Callable[..., CompanyFixture]
) -> None:
    ledger = Ledger(client, make_company())
    ledger.posted(
        [("411", 1000000, 0), ("701", 0, 1000000)],
        journal="VT",
        entry_date="2026-02-01",
    )
    ledger.posted(
        [("701", 200000, 0), ("411", 0, 200000)],
        journal="VT",
        entry_date="2026-02-02",
    )
    ledger.posted(
        [("521", 300000, 0), ("411", 0, 300000)],
        journal="BQ",
        entry_date="2026-02-03",
    )
    data = dashboard(ledger, "2026-02-04")
    assert data["year_to_date"]["revenue"] == "800000"
    assert data["year_to_date"]["result"] == "800000"
    assert data["receivables"] == "500000"
    assert data["treasury_total"] == "300000"
    assert sum(int(row["revenue"]) for row in data["monthly"]) == 800000
