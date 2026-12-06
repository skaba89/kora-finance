"use server";

import { refresh } from "next/cache";

import { api } from "@/lib/api/server";
import { failure, field } from "@/lib/actions/support";
import type { ActionState } from "./state";

export async function createBudgetAction(
  companyId: string,
  fiscalYearId: string,
  english: boolean,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const accountId = field(formData, "account_id");
  const amount = field(formData, "amount");
  if (!accountId || !/^(0|[1-9][0-9]{0,17})$/.test(amount)) {
    return { status: "error", message: english ? "Select an account and enter a valid integer amount." : "Sélectionnez un compte et saisissez un montant entier valide." };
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
