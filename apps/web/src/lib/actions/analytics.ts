"use server";

import { refresh } from "next/cache";

import { failure, field } from "@/lib/actions/support";
import { api } from "@/lib/api/server";
import type { ActionState } from "./state";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

type Weight = { center_id: string; weight: number };

const NO_WEIGHT = {
  fr: "Indiquez un poids pour au moins un centre.",
  en: "Give a weight to at least one cost centre.",
};

/** Poids `poids_<centre>` saisis (entiers 0 à 1 000 000, vides et zéros ignorés) ou message d'erreur. */
function readWeights(formData: FormData, english: boolean): Weight[] | string {
  const weights: Weight[] = [];
  for (const [name, raw] of formData.entries()) {
    if (!name.startsWith("poids_") || typeof raw !== "string" || raw.trim() === "") continue;
    const centerId = name.slice("poids_".length);
    const weight = Number(raw.trim());
    if (!UUID.test(centerId) || !Number.isInteger(weight) || weight < 0 || weight > 1_000_000) {
      return english ? "Weights must be whole numbers between 0 and 1,000,000." : "Les poids sont des nombres entiers entre 0 et 1 000 000.";
    }
    if (weight > 0) weights.push({ center_id: centerId, weight });
  }
  if (weights.length === 0) return english ? NO_WEIGHT.en : NO_WEIGHT.fr;
  return weights;
}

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

/** Nouvel axe analytique (P07-C) : code normalisé unique, catalogue sans ventilation. */
export async function createAxisAction(companyId: string, english: boolean, _: ActionState, formData: FormData): Promise<ActionState> {
  const code = field(formData, "code");
  const label = field(formData, "label");
  if (!code || !label) {
    return { status: "error", message: english ? "Fill in the code and the name." : "Renseignez le code et le libellé." };
  }
  const { error, response } = await (await api()).POST("/api/v1/companies/{company_id}/analytics/axes", {
    params: { path: { company_id: companyId } },
    body: { code, label },
  });
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: english ? "Analytic axis created." : "Axe analytique créé." };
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
  const weights = readWeights(formData, english);
  if (typeof weights === "string") return { status: "error", message: weights };
  const { error, response } = await (await api()).POST("/api/v1/companies/{company_id}/analytics/lines/{line_id}/allocation", {
    params: { path: { company_id: companyId, line_id: lineId } },
    body: { weights },
  });
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: english ? "Line allocated." : "Ligne ventilée." };
}

/**
 * Corrige une ventilation (V08d) : nouvelle version motivée et auditée ; la
 * ventilation initiale et le grand livre restent intacts. `expectedVersion` :
 * version affichée ; l'API refuse (409) si une autre correction est intervenue.
 */
export async function correctAllocationAction(
  companyId: string,
  lineId: string,
  expectedVersion: number,
  english: boolean,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const weights = readWeights(formData, english);
  if (typeof weights === "string") return { status: "error", message: weights };
  const reason = field(formData, "reason");
  if (reason.length < 3 || reason.length > 500) {
    return { status: "error", message: english ? "Give a reason (3 to 500 characters)." : "Indiquez un motif (3 à 500 caractères)." };
  }
  const { error, response } = await (await api()).POST("/api/v1/companies/{company_id}/analytics/lines/{line_id}/allocation/corrections", {
    params: { path: { company_id: companyId, line_id: lineId } },
    body: { weights, reason, expected_version: expectedVersion },
  });
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: english ? "Allocation corrected." : "Ventilation corrigée." };
}

/** Nouvelle valeur d'un axe (P07-C) : code normalisé, unique dans l'axe. */
export async function createAxisValueAction(companyId: string, axisId: string, english: boolean, _: ActionState, formData: FormData): Promise<ActionState> {
  const code = field(formData, "code");
  const label = field(formData, "label");
  if (!code || !label) {
    return { status: "error", message: english ? "Fill in the code and the name." : "Renseignez le code et le libellé." };
  }
  const { error, response } = await (await api()).POST("/api/v1/companies/{company_id}/analytics/axes/{axis_id}/values", {
    params: { path: { company_id: companyId, axis_id: axisId } },
    body: { code, label },
  });
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: english ? "Axis value created." : "Valeur d'axe créée." };
}

/** Poids saisis sur un axe, au format de l'API multi-axes, ou message d'erreur. */
function readAxisWeights(formData: FormData, english: boolean): { value_id: string; weight: number }[] | string {
  const weights = readWeights(formData, english);
  if (typeof weights !== "string") return weights.map(({ center_id, weight }) => ({ value_id: center_id, weight }));
  return weights === NO_WEIGHT.en || weights === NO_WEIGHT.fr
    ? (english ? "Give a weight to at least one value, or choose a template." : "Indiquez un poids pour au moins une valeur, ou choisissez un modèle.")
    : weights;
}

/** Nouveau modèle de ventilation d'un axe (nom unique, poids par valeur). */
export async function createAxisTemplateAction(companyId: string, axisId: string, english: boolean, _: ActionState, formData: FormData): Promise<ActionState> {
  const name = field(formData, "name");
  if (!name) return { status: "error", message: english ? "Name the template." : "Donnez un nom au modèle." };
  const weights = readAxisWeights(formData, english);
  if (typeof weights === "string") return { status: "error", message: weights };
  const { error, response } = await (await api()).POST("/api/v1/companies/{company_id}/analytics/axes/{axis_id}/templates", {
    params: { path: { company_id: companyId, axis_id: axisId } },
    body: { name, weights },
  });
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: english ? "Template created." : "Modèle créé." };
}

/**
 * Ventile une ligne sur un axe (`expectedVersion` 0) ou ajoute une correction
 * motivée à la version affichée. Un modèle choisi remplace les poids saisis.
 */
export async function saveAxisAllocationAction(
  target: { companyId: string; axisId: string; lineId: string; expectedVersion: number },
  english: boolean,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const templateId = field(formData, "template_id");
  let source: { template_id: string } | { weights: { value_id: string; weight: number }[] };
  if (templateId) {
    source = { template_id: templateId };
  } else {
    const weights = readAxisWeights(formData, english);
    if (typeof weights === "string") return { status: "error", message: weights };
    source = { weights };
  }
  const path = { company_id: target.companyId, axis_id: target.axisId, line_id: target.lineId };
  const client = await api();
  if (target.expectedVersion === 0) {
    const { error, response } = await client.POST("/api/v1/companies/{company_id}/analytics/axes/{axis_id}/lines/{line_id}/allocation", { params: { path }, body: source });
    if (!response.ok) return failure(error);
    refresh();
    return { status: "success", message: english ? "Line allocated on the axis." : "Ligne ventilée sur l'axe." };
  }
  const reason = field(formData, "reason");
  if (reason.length < 3 || reason.length > 500) {
    return { status: "error", message: english ? "Give a reason (3 to 500 characters)." : "Indiquez un motif (3 à 500 caractères)." };
  }
  const { error, response } = await client.POST("/api/v1/companies/{company_id}/analytics/axes/{axis_id}/lines/{line_id}/allocation/corrections", {
    params: { path },
    body: { ...source, reason, expected_version: target.expectedVersion },
  });
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: english ? "Axis allocation corrected." : "Ventilation de l'axe corrigée." };
}
