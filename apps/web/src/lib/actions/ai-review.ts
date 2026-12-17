"use server";

import { refresh } from "next/cache";

import { api } from "@/lib/api/server";
import { actionDictionary, failure, field } from "@/lib/actions/support";
import type { ActionState } from "./state";

/**
 * Demande un commentaire de la revue automatique de la période (7E). Le serveur décide
 * si l'assistant est permis ; l'IA ne reçoit que les codes de règle et leur nombre.
 */
export async function requestReviewCommentaryAction(
  companyId: string,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const t = await actionDictionary();
  const { error, response } = await (await api()).POST("/api/v1/companies/{company_id}/ai/review-commentaries", {
    params: { path: { company_id: companyId } },
    body: {
      fiscal_year_id: field(formData, "fiscal_year_id"),
      date_from: field(formData, "date_from") || null,
      date_to: field(formData, "date_to") || null,
    },
  });
  if (response.status === 503) return { status: "error", message: t.aiReview.unavailable };
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: t.aiReview.requested };
}
