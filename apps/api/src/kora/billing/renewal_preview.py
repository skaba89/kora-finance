"""Préparation d'une prochaine facture, sans émission ni reconduction automatique."""

from datetime import date

from kora.billing.service import MAX_AMOUNT, InvoiceInput, add_months
from kora.core.errors import BusinessRuleError
from kora.models.billing import SubscriptionInvoice


def preview_renewal(
    previous: SubscriptionInvoice,
    *,
    issue_date: date,
    due_date: date,
    amount_ht: int,
    vat_rate_bp: int,
) -> InvoiceInput:
    """Propose une période contiguë ; les prix et la TVA restent explicites."""
    if previous.cancelled_at is not None:
        raise BusinessRuleError("Facture annulée : renouvellement impossible.")
    if type(amount_ht) is not int or not 0 < amount_ht <= MAX_AMOUNT:
        raise BusinessRuleError("Montant entier strictement positif requis.")
    if type(vat_rate_bp) is not int or not 0 <= vat_rate_bp <= 10_000:
        raise BusinessRuleError("Taux de TVA invalide.")
    if due_date < issue_date or issue_date < previous.issue_date:
        raise BusinessRuleError("Dates de renouvellement invalides.")
    if not 1 <= previous.period_months <= 36:
        raise BusinessRuleError("Durée de période invalide.")
    if previous.period_end != add_months(previous.period_start, previous.period_months):
        raise BusinessRuleError("Période précédente incohérente.")
    return InvoiceInput(
        company_id=previous.company_id,
        label=previous.label,
        period_start=previous.period_end,
        period_months=previous.period_months,
        issue_date=issue_date,
        due_date=due_date,
        amount_ht=amount_ht,
        vat_rate_bp=vat_rate_bp,
        offer_code=previous.offer_code,
        offer_version=previous.offer_version,
    )
