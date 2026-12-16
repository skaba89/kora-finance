"use server";

import { refresh } from "next/cache";

import { api } from "@/lib/api/server";
import { actionDictionary, failure, field } from "@/lib/actions/support";
import type { ActionState } from "./state";
import { parseAmount } from "@/lib/amounts";
import { percentToBasisPoints } from "@/lib/rates";

/** Règles d'approbation datées des achats (L04). Montants saisis en unités
 * entières, transmis en chaînes de chiffres ; pourcentages convertis en points de
 * base sans flottant. Aucune écriture comptable. */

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
