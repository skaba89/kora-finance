import uuid
from datetime import date, datetime, timezone

import pytest

from kora.billing.renewal_preview import preview_renewal
from kora.core.errors import BusinessRuleError
from kora.models.billing import SubscriptionInvoice


def previous_invoice() -> SubscriptionInvoice:
    return SubscriptionInvoice(
        company_id=uuid.uuid4(),
        label="PME",
        period_start=date(2026, 12, 1),
        period_end=date(2027, 1, 1),
        period_months=1,
        issue_date=date(2026, 12, 1),
        offer_code="PME",
        offer_version=2,
    )


def test_renewal_preserves_scope_and_requires_explicit_price() -> None:
    previous = previous_invoice()
    result = preview_renewal(
        previous,
        issue_date=date(2027, 1, 1),
        due_date=date(2027, 1, 15),
        amount_ht=175_000,
        vat_rate_bp=0,
    )
    assert result.company_id == previous.company_id
    assert result.period_start == previous.period_end
    assert result.period_months == 1
    assert (result.offer_code, result.offer_version) == ("PME", 2)
    assert (result.amount_ht, result.vat_rate_bp) == (175_000, 0)


def test_cancelled_invoice_cannot_be_renewed() -> None:
    previous = previous_invoice()
    previous.cancelled_at = datetime(2026, 12, 2, tzinfo=timezone.utc)
    with pytest.raises(BusinessRuleError, match="Facture annulée"):
        preview_renewal(
            previous,
            issue_date=date(2027, 1, 1),
            due_date=date(2027, 1, 15),
            amount_ht=175_000,
            vat_rate_bp=0,
        )
