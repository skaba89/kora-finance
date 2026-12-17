"use server";

import { refresh } from "next/cache";

import { api } from "@/lib/api/server";
import { actionDictionary, failure, field } from "@/lib/actions/support";
import type { ActionState } from "./state";

/**
 * Enregistre les déclenchements automatiques de l'assistant IA (7F). Le serveur
 * vérifie le droit de modifier le dossier, le module et la révision.
 */
export async function updateAiAutomationAction(
  companyId: string,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const t = await actionDictionary();
  const revision = Number.parseInt(field(formData, "revision"), 10);
  const { error, response } = await (await api()).PUT("/api/v1/companies/{company_id}/ai/automation", {
    params: { path: { company_id: companyId } },
    body: {
      draft_from_attachment: formData.get("draft_from_attachment") === "on",
      categorize_statements: formData.get("categorize_statements") === "on",
      expected_revision: Number.isNaN(revision) ? 0 : revision,
    },
  });
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: t.aiAutomation.saved };
}
