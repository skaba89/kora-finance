"use server";

import { refresh } from "next/cache";

import { actionDictionary, failure, field, optionalField } from "@/lib/actions/support";
import { parseAmount } from "@/lib/amounts";
import { api } from "@/lib/api/server";
import { en } from "@/lib/i18n/en";
import { percentToBasisPoints } from "@/lib/rates";
import type { ActionState } from "./state";

/**
 * Facturation des abonnements Kora (C02-A), administration plateforme.
 * Aucun paiement en ligne : un règlement est saisi après réception (virement,
 * espèces, chèque ou Mobile Money avec sa référence). Montants en chaînes.
 */

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const METHODS = new Set(["BANK_TRANSFER", "CASH", "CHEQUE", "MOBILE_MONEY"]);
type Method = "BANK_TRANSFER" | "CASH" | "CHEQUE" | "MOBILE_MONEY";

async function invalid(french: string, english: string): Promise<ActionState> {
  const t = await actionDictionary();
  return { status: "error", message: t === en ? english : french };
}

export async function createSubscriptionInvoiceAction(_: ActionState, formData: FormData): Promise<ActionState> {
  const companyId = field(formData, "company_id");
  const label = field(formData, "label");
  const periodStart = field(formData, "period_start");
  const issueDate = field(formData, "issue_date");
  const dueDate = field(formData, "due_date");
  const months = Number.parseInt(field(formData, "period_months"), 10);
  const amount = parseAmount(field(formData, "amount_ht"), 0);
  const rate = percentToBasisPoints(field(formData, "vat_rate"));
  if (!UUID.test(companyId) || !label || ![periodStart, issueDate, dueDate].every((d) => ISO_DATE.test(d))) {
    return invalid("Dossier, libellé et dates sont requis.", "Company, label and dates are required.");
  }
  if (!Number.isInteger(months) || months < 1 || months > 36) {
    return invalid("Durée entre 1 et 36 mois.", "Duration between 1 and 36 months.");
  }
  if (amount === null || amount === "0") return invalid("Montant HT invalide.", "Invalid amount excluding tax.");
  if (rate === null) return invalid("Taux de TVA invalide (ex. 0 ou 18).", "Invalid VAT rate (e.g. 0 or 18).");
  const { error, response } = await (await api()).POST("/api/v1/platform/billing/invoices", {
    body: {
      company_id: companyId,
      label,
      period_start: periodStart,
      period_months: months,
      issue_date: issueDate,
      due_date: dueDate,
      amount_ht: amount,
      vat_rate_bp: rate,
    },
  });
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: (await actionDictionary()).common.saved };
}

export async function recordSubscriptionPaymentAction(
  invoiceId: string,
  idempotencyKey: string,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const amount = parseAmount(field(formData, "amount"), 0);
  const method = field(formData, "method");
  const receivedOn = field(formData, "received_on");
  if (amount === null || amount === "0") return invalid("Montant invalide.", "Invalid amount.");
  if (!METHODS.has(method) || !ISO_DATE.test(receivedOn)) {
    return invalid("Mode et date de réception requis.", "Method and receipt date are required.");
  }
  const { error, response } = await (await api()).POST("/api/v1/platform/billing/invoices/{invoice_id}/payments", {
    params: { path: { invoice_id: invoiceId } },
    body: {
      amount,
      method: method as Method,
      reference: optionalField(formData, "reference"),
      received_on: receivedOn,
      idempotency_key: idempotencyKey,
      note: optionalField(formData, "note"),
    },
  });
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: (await actionDictionary()).common.saved };
}

export async function cancelSubscriptionInvoiceAction(
  invoiceId: string,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const reason = field(formData, "reason");
  if (reason.length < 10) return invalid("Motif d'au moins 10 caractères.", "Reason of at least 10 characters.");
  const { error, response } = await (await api()).POST(
    "/api/v1/platform/billing/invoices/{invoice_id}/cancellation",
    { params: { path: { invoice_id: invoiceId } }, body: { reason } },
  );
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: (await actionDictionary()).common.saved };
}
