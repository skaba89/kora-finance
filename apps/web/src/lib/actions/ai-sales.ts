"use server";

import { refresh } from "next/cache";

import { api } from "@/lib/api/server";
import { actionDictionary, failure, field } from "@/lib/actions/support";
import type { ActionState } from "./state";

/**
 * Décrit une facture ou un devis en une phrase (7H). Le serveur décide si l'assistant
 * est permis ; l'IA ne propose qu'un brouillon contrôlé par Kora. Aucun document n'est
 * créé ici.
 */
export async function createAiSalesDraftAction(
  companyId: string,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const t = await actionDictionary();
  const text = field(formData, "text");
  const { error, response } = await (await api()).POST("/api/v1/companies/{company_id}/ai/sales-drafts", {
    params: { path: { company_id: companyId } },
    body: { text },
  });
  if (response.status === 503) return { status: "error", message: t.aiSales.unavailable };
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: t.aiSales.asked };
}

/**
 * « Créer le brouillon » : le service des ventes crée un brouillon (jamais émis,
 * numéroté ni envoyé) avec les seules valeurs contrôlées par Kora. Idempotent : un
 * second clic renvoie le même brouillon.
 */
export async function applyAiSalesDraftAction(
  companyId: string,
  draftId: string,
  _: ActionState,
): Promise<ActionState> {
  const t = await actionDictionary();
  const { error, response } = await (await api()).POST(
    "/api/v1/companies/{company_id}/ai/sales-drafts/{draft_id}/apply",
    { params: { path: { company_id: companyId, draft_id: draftId } } },
  );
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: t.aiSales.created };
}
