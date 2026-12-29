"use server";

import { refresh } from "next/cache";

import { api } from "@/lib/api/server";
import { actionDictionary, failure, field } from "@/lib/actions/support";
import type { ActionState } from "./state";

/**
 * Décrit une opération en une phrase (7G). Le serveur décide si l'assistant est permis ;
 * l'IA ne propose que les paramètres de la saisie guidée, contrôlés par Kora. Aucune
 * écriture n'est créée : la personne ouvre ensuite le formulaire pré-rempli.
 */
export async function createAiGuidedDraftAction(
  companyId: string,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const t = await actionDictionary();
  const text = field(formData, "text");
  const { error, response } = await (await api()).POST("/api/v1/companies/{company_id}/ai/guided-drafts", {
    params: { path: { company_id: companyId } },
    body: { text },
  });
  if (response.status === 503) return { status: "error", message: t.aiGuided.unavailable };
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: t.aiGuided.asked };
}
