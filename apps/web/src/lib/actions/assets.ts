"use server";

import { refresh } from "next/cache";

import { failure, field } from "@/lib/actions/support";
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
