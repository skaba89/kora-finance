"use server";

import { refresh } from "next/cache";

import { api } from "@/lib/api/server";
import { actionDictionary, failure, field } from "@/lib/actions/support";
import type { ActionState } from "./state";

/**
 * Pose une question sur les pièces du dossier (A09). Le serveur décide si l'assistant
 * est permis ; Kora cherche les passages, l'IA répond en les citant, Kora contrôle.
 * Rien n'est modifié.
 */
export async function askAiDocQuestionAction(
  companyId: string,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const t = await actionDictionary();
  const question = field(formData, "question");
  const { error, response } = await (await api()).POST("/api/v1/companies/{company_id}/ai/doc-questions", {
    params: { path: { company_id: companyId } },
    body: { question },
  });
  if (response.status === 503) return { status: "error", message: t.aiDocs.unavailable };
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: t.aiDocs.asked };
}
