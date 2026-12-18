"use server";

import { refresh } from "next/cache";

import { api } from "@/lib/api/server";
import { actionDictionary, failure, field } from "@/lib/actions/support";
import { exportJobBody } from "@/lib/export-jobs";
import type { ActionState } from "./state";

/**
 * Met en file la préparation d'un export comptable (L16b). L'API vérifie les droits,
 * la période, le quota d'exports et le nombre de préparations en cours ; le fichier
 * sera téléchargeable depuis la page « Exports préparés ».
 */
export async function requestExportJobAction(
  companyId: string,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const t = await actionDictionary();
  const body = exportJobBody({
    kind: field(formData, "kind"),
    format: field(formData, "format"),
    fiscalYearId: field(formData, "fiscal_year_id"),
    dateFrom: field(formData, "date_from"),
    dateTo: field(formData, "date_to"),
    accountId: field(formData, "account_id"),
  });
  if (body === null) return { status: "error", message: t.exportJobs.invalid };
  const { error, response } = await (await api()).POST("/api/v1/companies/{company_id}/export-jobs", {
    params: { path: { company_id: companyId } },
    body,
  });
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: t.exportJobs.queuedMessage };
}
