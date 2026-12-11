"use server";

import { refresh } from "next/cache";

import { failure, field, optionalField } from "@/lib/actions/support";
import { parseAmount } from "@/lib/amounts";
import { api } from "@/lib/api/server";
import type { ActionState } from "./state";

const DATE = /^\d{4}-\d{2}-\d{2}$/;

/** Inscription au registre (V09c) : aucune écriture comptable n'est générée. */
export async function createAssetAction(
  companyId: string,
  decimals: number,
  english: boolean,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const code = field(formData, "code");
  const label = field(formData, "label");
  const acquiredOn = field(formData, "acquired_on");
  const cost = parseAmount(field(formData, "cost"), decimals);
  const residual = parseAmount(field(formData, "residual"), decimals);
  const periods = Number.parseInt(field(formData, "periods"), 10);
  if (!code || !label || !DATE.test(acquiredOn) || !cost || cost === "0" || residual === null || !(periods >= 1 && periods <= 1200)) {
    return {
      status: "error",
      message: english
        ? "Fill in the reference, description, date, a positive cost and a duration between 1 and 1200."
        : "Renseignez la référence, la désignation, la date, un coût positif et une durée entre 1 et 1200.",
    };
  }
  if (BigInt(residual) > BigInt(cost)) {
    return { status: "error", message: english ? "Residual value cannot exceed cost." : "La valeur résiduelle ne peut pas dépasser le coût." };
  }
  const { error, response } = await (await api()).POST("/api/v1/companies/{company_id}/fixed-assets", {
    params: { path: { company_id: companyId } },
    body: { code, label, acquired_on: acquiredOn, cost, residual, periods },
  });
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: english ? "Fixed asset recorded." : "Immobilisation enregistrée." };
}

/**
 * Cession (P18) : aperçu ou enregistrement de proposition.
 * Jamais de validation d'écriture — `posting_disabled` côté API.
 */
export async function disposalProposalAction(
  companyId: string,
  assetId: string,
  decimals: number,
  english: boolean,
  maxPeriods: number,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const disposedOn = field(formData, "disposed_on");
  const proceeds = parseAmount(field(formData, "proceeds"), decimals);
  const completed = Number.parseInt(field(formData, "completed_periods"), 10);
  const kind = field(formData, "kind");
  const note = optionalField(formData, "note");
  const intent = field(formData, "intent") || "preview";
  if (
    !DATE.test(disposedOn) ||
    proceeds === null ||
    !(completed >= 0 && completed <= maxPeriods) ||
    (kind !== "current" && kind !== "hao")
  ) {
    return {
      status: "error",
      message: english
        ? "Fill in the disposal date, proceeds and completed periods."
        : "Renseignez la date de cession, le produit et le nombre de périodes écoulées.",
    };
  }
  const disposalKind = kind === "hao" ? ("hao" as const) : ("current" as const);
  const body = {
    disposed_on: disposedOn,
    proceeds,
    completed_periods: completed,
    kind: disposalKind,
    note: note ?? undefined,
  };
  const client = await api();
  if (intent === "record") {
    const { data, error, response } = await client.POST(
      "/api/v1/companies/{company_id}/fixed-assets/{asset_id}/disposal-proposals",
      { params: { path: { company_id: companyId, asset_id: assetId } }, body },
    );
    if (!response.ok || !data) return failure(error);
    return {
      status: "success",
      message: english
        ? "Disposal proposal recorded in the audit trail (no journal entry posted)."
        : "Proposition de cession enregistrée dans l'audit (aucune écriture validée).",
      data: { proposal: data },
    };
  }
  const { data, error, response } = await client.POST(
    "/api/v1/companies/{company_id}/fixed-assets/{asset_id}/disposal-preview",
    { params: { path: { company_id: companyId, asset_id: assetId } }, body },
  );
  if (!response.ok || !data) return failure(error);
  return { status: "success", data: { proposal: data } };
}
