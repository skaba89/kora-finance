"""PDF de facture d'abonnement et de reçu de paiement (C02-A).

Document neutre rendu par `kora.exports.pdf` (A4, police DejaVu). Aucune mention
légale inventée : les identifiants de DSIG viennent de la configuration et le
PDF signale leur absence. Les mentions obligatoires restent à valider.
"""

from datetime import datetime

from kora.billing.service import InvoiceStatus
from kora.exports.document import Column, Document, Section, format_amount, format_date
from kora.models.billing import PaymentMethod, SubscriptionInvoice, SubscriptionPayment

METHOD_LABELS = {
    PaymentMethod.BANK_TRANSFER.value: "Virement bancaire",
    PaymentMethod.CASH.value: "Espèces",
    PaymentMethod.CHEQUE.value: "Chèque",
    PaymentMethod.MOBILE_MONEY.value: "Mobile Money",
}
STATUS_LABELS = {
    InvoiceStatus.ISSUED: "Émise",
    InvoiceStatus.PARTIALLY_PAID: "Partiellement payée",
    InvoiceStatus.PAID: "Payée",
    InvoiceStatus.OVERDUE: "Impayée échue",
    InvoiceStatus.CANCELLED: "Annulée",
}
MISSING_IDENTIFIERS = "Identifiants légaux de l'émetteur (RCCM, NIF) non renseignés"
MANUAL_NOTE = (
    "Règlements saisis manuellement par DSIG (virement, espèces, chèque, Mobile Money) : "
    "aucun paiement en ligne."
)


def _rate(rate_bp: int) -> str:
    whole, fraction = divmod(rate_bp, 100)
    return f"{whole},{fraction:02d} %" if fraction else f"{whole} %"


def invoice_document(
    invoice: SubscriptionInvoice,
    company_name: str,
    payments: list[SubscriptionPayment],
    status: InvoiceStatus,
    *,
    issuer_name: str,
    issuer_identifiers: str | None,
    generated_at: datetime,
) -> Document:
    header = Section(None, [Column("Rubrique", width=24), Column("Valeur", width=60)])
    header.add("Numéro", invoice.number)
    header.add("Client (dossier)", company_name)
    header.add("Date d'émission", format_date(invoice.issue_date))
    header.add("Échéance", format_date(invoice.due_date))
    header.add("État", STATUS_LABELS[status])
    if invoice.offer_code is not None:
        header.add("Offre", f"{invoice.offer_code} v{invoice.offer_version}")
    if invoice.cancel_reason is not None:
        header.add("Motif d'annulation", invoice.cancel_reason)

    lines = Section(
        "Détail",
        [
            Column("Désignation", width=40),
            Column("Période", width=24),
            Column("Montant HT", "amount", 16),
        ],
    )
    period = f"{format_date(invoice.period_start)} au {format_date(invoice.period_end)} (exclu)"
    lines.add(invoice.label, period, invoice.amount_ht)
    lines.add("Total HT", "", invoice.amount_ht, style="subtotal")
    lines.add(f"TVA ({_rate(invoice.vat_rate_bp)})", "", invoice.vat_amount)
    lines.add("Total TTC", "", invoice.amount_ttc, style="total")
    lines.add("Déjà réglé", "", invoice.paid_amount)
    lines.add("Reste dû", "", invoice.amount_ttc - invoice.paid_amount, style="total")
    sections = [header, lines]
    if payments:
        settled = Section(
            "Règlements reçus",
            [
                Column("Reçu", width=18),
                Column("Date", "date", 12),
                Column("Mode", width=18),
                Column("Référence", width=22),
                Column("Montant", "amount", 16),
            ],
        )
        for payment in payments:
            settled.add(
                payment.receipt_number,
                payment.received_on,
                METHOD_LABELS[payment.method],
                payment.reference or "—",
                payment.amount,
            )
        sections.append(settled)
    notes = [MANUAL_NOTE]
    if invoice.vat_rate_bp == 0:
        notes.append("Aucune TVA appliquée (taux saisi : 0 %).")
    notes.append("Mentions légales de facturation à valider par un expert-comptable guinéen.")
    return Document(
        title=f"Facture d'abonnement {invoice.number}",
        company_name=issuer_name,
        identifiers=issuer_identifiers or MISSING_IDENTIFIERS,
        period=f"Abonnement Kora Finance — {company_name}",
        currency=invoice.currency,
        generated_at=generated_at,
        sections=sections,
        notes=notes,
    )


def receipt_document(
    payment: SubscriptionPayment,
    invoice: SubscriptionInvoice,
    company_name: str,
    *,
    issuer_name: str,
    issuer_identifiers: str | None,
    generated_at: datetime,
) -> Document:
    body = Section(None, [Column("Rubrique", width=24), Column("Valeur", width=60)])
    body.add("Reçu", payment.receipt_number)
    body.add("Client (dossier)", company_name)
    body.add("Facture réglée", invoice.number)
    body.add("Date de réception", format_date(payment.received_on))
    body.add("Mode de paiement", METHOD_LABELS[payment.method])
    body.add("Référence", payment.reference or "—")
    body.add("Montant reçu", f"{format_amount(payment.amount, 0)} {invoice.currency}")
    if payment.note:
        body.add("Note", payment.note)
    return Document(
        title=f"Reçu de paiement {payment.receipt_number}",
        company_name=issuer_name,
        identifiers=issuer_identifiers or MISSING_IDENTIFIERS,
        period=f"Abonnement Kora Finance — {company_name}",
        currency=invoice.currency,
        generated_at=generated_at,
        sections=[body],
        notes=[MANUAL_NOTE],
    )
