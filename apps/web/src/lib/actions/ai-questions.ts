"use server";

import { refresh } from "next/cache";

import { api } from "@/lib/api/server";
import { actionDictionary, failure, field } from "@/lib/actions/support";
import type { ActionState } from "./state";

/**
 * Pose une question sur les chiffres du dossier (7D). Le serveur décide si l'assistant
 * est permis ; l'IA ne choisit qu'un indicateur, Kora calcule la réponse.
 */
export async function askAiQuestionAction(
  companyId: string,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const t = await actionDictionary();
  const question = field(formData, "question");
  const { error, response } = await (await api()).POST("/api/v1/companies/{company_id}/ai/questions", {
    params: { path: { company_id: companyId } },
    body: { question },
  });
  if (response.status === 503) return { status: "error", message: t.aiQuestions.unavailable };
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: t.aiQuestions.asked };
}
