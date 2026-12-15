"use server";

import { refresh } from "next/cache";

import { failure, field, optionalField } from "@/lib/actions/support";
import type { components } from "@/lib/api/schema";
import { api, publicApi, toApiError } from "@/lib/api/server";
import { isShareToken, parseLinkDays } from "@/lib/funding";
import type { ActionState } from "./state";

const DATE = /^\d{4}-\d{2}-\d{2}$/;

/** Génère et fige les quatre documents (instantané unique, quota d'exports). */
export async function createFundingPackAction(
  companyId: string,
  english: boolean,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const fiscalYearId = field(formData, "fiscal_year_id");
  const dateTo = optionalField(formData, "date_to");
  if (!fiscalYearId || (dateTo !== null && !DATE.test(dateTo))) {
    return { status: "error", message: english ? "Select a fiscal year and a valid date." : "Sélectionnez un exercice et une date valide." };
  }
  const { error, response } = await (await api()).POST("/api/v1/companies/{company_id}/funding/packs", {
    params: { path: { company_id: companyId } },
    body: { fiscal_year_id: fiscalYearId, date_to: dateTo },
  });
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: english ? "Funding pack generated and frozen." : "Dossier de financement généré et figé." };
}

/**
 * Crée un lien de consultation. Le jeton n'est renvoyé qu'ici, une seule fois :
 * l'API n'en garde que l'empreinte. Le formulaire construit l'adresse complète
 * côté navigateur (origine visible de l'utilisateur).
 */
export async function createFundingLinkAction(
  companyId: string,
  packId: string,
  english: boolean,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const recipient = field(formData, "recipient");
  const days = parseLinkDays(field(formData, "expires_in_days"));
  if (!recipient || recipient.length > 200 || days === null) {
    return { status: "error", message: english ? "Enter the recipient and a duration between 1 and 90 days." : "Indiquez le destinataire et une durée entre 1 et 90 jours." };
  }
  const { data, error, response } = await (await api()).POST("/api/v1/companies/{company_id}/funding/packs/{pack_id}/links", {
    params: { path: { company_id: companyId, pack_id: packId } },
    body: { recipient, expires_in_days: days },
  });
  if (!response.ok || !data) return failure(error);
  refresh();
  return {
    status: "success",
    message: english ? "Link created. Copy it now: it will not be shown again." : "Lien créé. Copiez-le maintenant : il ne sera plus affiché.",
    data: { token: data.token, recipient: data.recipient, expires_at: data.expires_at },
  };
}

/** Révocation définitive : le lien cesse immédiatement de fonctionner. */
export async function revokeFundingLinkAction(
  companyId: string,
  linkId: string,
  english: boolean,
  _: ActionState,
  _formData: FormData,
): Promise<ActionState> {
  const { error, response } = await (await api()).POST("/api/v1/companies/{company_id}/funding/links/{link_id}/revoke", {
    params: { path: { company_id: companyId, link_id: linkId } },
  });
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: english ? "Link revoked." : "Lien révoqué." };
}

export type SharedFundingPack = components["schemas"]["SharedFundingPackOut"];
export type ConsultResult = { ok: true; pack: SharedFundingPack } | { ok: false; message: string };

/**
 * Consultation par le tiers destinataire, sans compte. Le jeton est lu dans le
 * fragment par le navigateur puis transmis ici dans le corps de la requête.
 * Chaque ouverture est journalisée pour le dossier.
 */
export async function consultFundingShareAction(token: string, english: boolean): Promise<ConsultResult> {
  const invalid = english
    ? "This viewing link is invalid, expired or revoked."
    : "Ce lien de consultation est invalide, expiré ou révoqué.";
  if (!isShareToken(token)) return { ok: false, message: invalid };
  const { data, error } = await (await publicApi()).POST("/api/v1/funding-shares/consult", { body: { token } });
  if (data) return { ok: true, pack: data };
  return { ok: false, message: toApiError(error, invalid).detail };
}
