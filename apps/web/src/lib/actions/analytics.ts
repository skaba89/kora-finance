"use server";

import { refresh } from "next/cache";

import { failure, field } from "@/lib/actions/support";
import { api } from "@/lib/api/server";
import type { ActionState } from "./state";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

/** Nouveau centre analytique (V08c) : code unique dans le dossier, audité par l'API. */
export async function createCenterAction(companyId: string, english: boolean, _: ActionState, formData: FormData): Promise<ActionState> {
  const code = field(formData, "code");
  const label = field(formData, "label");
  if (!code || !label) {
    return { status: "error", message: english ? "Fill in the code and the name." : "Renseignez le code et le libellé." };
  }
  const { error, response } = await (await api()).POST("/api/v1/companies/{company_id}/analytics/centers", {
    params: { path: { company_id: companyId } },
    body: { code, label },
  });
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: english ? "Cost centre created." : "Centre analytique créé." };
}

/**
 * Ventile une ligne validée au prorata des poids saisis (entiers ≥ 1, centres
 * laissés vides ignorés). L'API calcule les montants exacts ; le grand livre
 * n'est pas modifié et une ligne déjà ventilée est refusée (409).
 */
export async function allocateLineAction(
  companyId: string,
  lineId: string,
  english: boolean,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const weights: { center_id: string; weight: number }[] = [];
  for (const [name, raw] of formData.entries()) {
    if (!name.startsWith("poids_") || typeof raw !== "string" || raw.trim() === "") continue;
    const centerId = name.slice("poids_".length);
    const weight = Number(raw.trim());
    if (!UUID.test(centerId) || !Number.isInteger(weight) || weight < 0 || weight > 1_000_000) {
      return { status: "error", message: english ? "Weights must be whole numbers between 0 and 1,000,000." : "Les poids sont des nombres entiers entre 0 et 1 000 000." };
    }
    if (weight > 0) weights.push({ center_id: centerId, weight });
  }
  if (weights.length === 0) {
    return { status: "error", message: english ? "Give a weight to at least one cost centre." : "Indiquez un poids pour au moins un centre." };
  }
  const { error, response } = await (await api()).POST("/api/v1/companies/{company_id}/analytics/lines/{line_id}/allocation", {
    params: { path: { company_id: companyId, line_id: lineId } },
    body: { weights },
  });
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: english ? "Line allocated." : "Ligne ventilée." };
}
