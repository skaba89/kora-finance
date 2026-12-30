"use server";

import { refresh } from "next/cache";

import { api } from "@/lib/api/server";
import { actionDictionary, failure, field } from "@/lib/actions/support";
import type { ActionState } from "./state";

/**
 * Colle un texte (signature d'e-mail, en-tête de facture, carte de visite) pour
 * préparer une fiche tiers (7I). Le serveur décide si l'assistant est permis ; l'IA ne
 * fait que recopier les coordonnées, contrôlées par Kora. Aucune fiche n'est créée : la
 * personne ouvre ensuite le formulaire pré-rempli.
 */
export async function createAiPartnerDraftAction(
  companyId: string,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const t = await actionDictionary();
  const text = field(formData, "text");
  const { error, response } = await (await api()).POST("/api/v1/companies/{company_id}/ai/partner-drafts", {
    params: { path: { company_id: companyId } },
    body: { text },
  });
  if (response.status === 503) return { status: "error", message: t.aiPartners.unavailable };
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: t.aiPartners.asked };
}
