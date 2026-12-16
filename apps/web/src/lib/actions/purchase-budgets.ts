"use server";

import { refresh } from "next/cache";

import { api } from "@/lib/api/server";
import { actionDictionary, failure, field } from "@/lib/actions/support";
import type { ActionState } from "./state";
import { parseAmount } from "@/lib/amounts";
import { percentToBasisPoints } from "@/lib/rates";

/** Budgets d'achat et règles d'approbation datées (L04). Montants saisis en unités
 * entières, transmis en chaînes de chiffres ; pourcentages convertis en points de
 * base sans flottant. Aucune écriture comptable. */

export async function createPurchaseBudgetAction(
  companyId: string,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const t = await actionDictionary();
  const amount = parseAmount(field(formData, "amount_ht"), 0);
  if (amount === null) return { status: "error", message: t.purchaseBudgets.amountInvalid };
  const { error, response } = await (await api()).POST(
    "/api/v1/companies/{company_id}/purchase-budgets",
    {
      params: { path: { company_id: companyId } },
      body: {
        fiscal_year_id: field(formData, "fiscal_year_id"),
        label: field(formData, "label"),
        amount_ht: amount,
      },
    },
  );
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: t.purchaseBudgets.created };
}

export async function updatePurchaseBudgetAction(
  companyId: string,
  budgetId: string,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const t = await actionDictionary();
  const amount = parseAmount(field(formData, "amount_ht"), 0);
  if (amount === null) return { status: "error", message: t.purchaseBudgets.amountInvalid };
  const { error, response } = await (await api()).PATCH(
    "/api/v1/companies/{company_id}/purchase-budgets/{budget_id}",
    {
      params: { path: { company_id: companyId, budget_id: budgetId } },
      body: { amount_ht: amount },
    },
  );
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: t.purchaseBudgets.updated };
}

export async function deletePurchaseBudgetAction(
  companyId: string,
  budgetId: string,
  _: ActionState,
): Promise<ActionState> {
  const { error, response } = await (await api()).DELETE(
    "/api/v1/companies/{company_id}/purchase-budgets/{budget_id}",
    { params: { path: { company_id: companyId, budget_id: budgetId } } },
  );
  if (!response.ok) return failure(error);
  const t = await actionDictionary();
  refresh();
  return { status: "success", message: t.purchaseBudgets.deleted };
}

/** Nouvelle version datée des règles (jamais de modification d'une version). */
export async function addPurchaseApprovalRuleAction(
  companyId: string,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const t = await actionDictionary();
  const alert = percentToBasisPoints(field(formData, "budget_alert_percent"));
  if (alert === null || alert < 1 || alert > 10000) {
    return { status: "error", message: t.purchaseBudgets.alertInvalid };
  }
  const rawThreshold = field(formData, "dual_approval_threshold_ttc");
  const threshold = rawThreshold ? parseAmount(rawThreshold, 0) : null;
  if (rawThreshold && (threshold === null || threshold === "0")) {
    return { status: "error", message: t.purchaseBudgets.thresholdInvalid };
  }
  const { error, response } = await (await api()).POST(
    "/api/v1/companies/{company_id}/purchase-approval-rules",
    {
      params: { path: { company_id: companyId } },
      body: {
        effective_from: field(formData, "effective_from"),
        dual_approval_threshold_ttc: threshold,
        budget_alert_bp: alert,
        note: field(formData, "note") || null,
      },
    },
  );
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: t.purchaseBudgets.ruleAdded };
}
