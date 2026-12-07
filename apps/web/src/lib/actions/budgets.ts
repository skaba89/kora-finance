"use server";

import { refresh } from "next/cache";

import { api } from "@/lib/api/server";
import { failure, field } from "@/lib/actions/support";
import { parseAmount } from "@/lib/amounts";
import { parseMonthlyWeights } from "@/lib/budget-phasing";
import type { ActionState } from "./state";

export async function createBudgetAction(
  companyId: string,
  fiscalYearId: string,
  decimals: number,
  english: boolean,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const accountId = field(formData, "account_id");
  const amount = parseAmount(field(formData, "amount"), decimals);
  if (!accountId || amount === null) {
    return { status: "error", message: english ? "Select an account and enter a valid amount." : "Sélectionnez un compte et saisissez un montant valide." };
  }
  const { error, response } = await (await api()).POST(
    "/api/v1/companies/{company_id}/budgets",
    {
      params: { path: { company_id: companyId } },
      body: { fiscal_year_id: fiscalYearId, account_id: accountId, amount },
    },
  );
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: english ? "Budget created." : "Budget créé." };
}

/**
 * Révision d'un budget (V07d) : nouveau montant et motif obligatoire, audités.
 * `expectedRevision` est la révision affichée : l'API refuse (409) si quelqu'un
 * a révisé le budget entre-temps. Le montant initial reste conservé.
 */
export async function reviseBudgetAction(
  companyId: string,
  budgetId: string,
  expectedRevision: number,
  decimals: number,
  english: boolean,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const amount = parseAmount(field(formData, "amount"), decimals);
  const reason = field(formData, "reason");
  if (amount === null || reason.length < 3 || reason.length > 500) {
    return { status: "error", message: english ? "Enter a valid amount and a reason (3 to 500 characters)." : "Saisissez un montant valide et un motif (3 à 500 caractères)." };
  }
  const { error, response } = await (await api()).POST("/api/v1/companies/{company_id}/budgets/{budget_id}/revisions", {
    params: { path: { company_id: companyId, budget_id: budgetId } },
    body: { amount, reason, expected_revision: expectedRevision },
  });
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: english ? "Budget revised." : "Budget révisé." };
}

/**
 * Profil saisonnier d'un budget (V07e) : un poids relatif par mois de l'exercice
 * (champs `poids_<index>`), audité et versionné. `expectedVersion` : version
 * affichée ; l'API refuse (409) si le profil a changé entre-temps.
 */
export async function phaseBudgetAction(
  companyId: string,
  budgetId: string,
  expectedVersion: number,
  months: number,
  english: boolean,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const weights = parseMonthlyWeights([...Array(months).keys()].map(index => field(formData, `poids_${index}`)), months);
  if (weights === null) {
    return { status: "error", message: english ? "Enter one whole weight per month (0 to 1,000,000), at least one above zero." : "Saisissez un poids entier par mois (0 à 1 000 000), au moins un non nul." };
  }
  const { error, response } = await (await api()).POST("/api/v1/companies/{company_id}/budgets/{budget_id}/phasings", {
    params: { path: { company_id: companyId, budget_id: budgetId } },
    body: { weights, expected_version: expectedVersion },
  });
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: english ? "Monthly profile saved." : "Profil mensuel enregistré." };
}
