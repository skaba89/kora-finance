"use server";

import { refresh } from "next/cache";

import { api } from "@/lib/api/server";
import { actionDictionary, failure, field } from "@/lib/actions/support";
import type { ActionState } from "./state";

/**
 * Lance le contrôle d'intégrité de l'exercice et conserve le résultat (P2-08b). Lecture
 * seule des écritures ; le serveur réserve l'action aux rôles qui valident les écritures.
 */
export async function runIntegrityCheckAction(companyId: string, _: ActionState, formData: FormData): Promise<ActionState> {
  const t = await actionDictionary();
  const { error, response } = await (await api()).POST("/api/v1/companies/{company_id}/integrity/runs", {
    params: { path: { company_id: companyId }, query: { fiscal_year_id: field(formData, "fiscal_year_id") } },
  });
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: t.integrity.history.recorded };
}
