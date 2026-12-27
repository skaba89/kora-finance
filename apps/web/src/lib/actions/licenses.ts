"use server";

import { refresh } from "next/cache";

import { api } from "@/lib/api/server";
import { parseOfferValue } from "@/lib/commercial";
import type { ActionState } from "./state";
import { actionDictionary, failure, field } from "./support";

/**
 * Suspend (ou réactive) une période de licence. `currentlySuspended` est l'état
 * affiché à l'administrateur : il est transmis comme état attendu, et l'API
 * refuse (409) une demande fondée sur un état devenu obsolète. Le motif est
 * validé par l'API et conservé dans le journal d'audit.
 */
export async function changeLicenseSuspensionAction(
  clientId: string,
  licenseId: string,
  currentlySuspended: boolean,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const { response, error } = await (await api()).PUT(
    "/api/v1/platform/module-clients/{client_id}/licenses/{license_id}/suspension",
    {
      params: { path: { client_id: clientId, license_id: licenseId } },
      body: {
        suspended: !currentlySuspended,
        expected_suspended: currentlySuspended,
        reason: field(formData, "reason"),
      },
    },
  );
  if (!response.ok) return failure(error);
  refresh();
  const t = await actionDictionary();
  return { status: "success", message: t.common.saved };
}

/**
 * Convertit une période d'essai en période payante (M6c10). Idempotent côté
 * API : un double envoi répond `changed:false` sans second événement d'audit.
 * La conversion est définitive (aucun retour à l'essai), une période suspendue
 * est refusée (422) et aucun paiement n'est enregistré.
 */
export async function activateLicenseAction(
  clientId: string,
  licenseId: string,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const { response, error } = await (await api()).PUT(
    "/api/v1/platform/module-clients/{client_id}/licenses/{license_id}/activation",
    {
      params: { path: { client_id: clientId, license_id: licenseId } },
      body: { reason: field(formData, "reason") },
    },
  );
  if (!response.ok) return failure(error);
  refresh();
  const t = await actionDictionary();
  return { status: "success", message: t.common.saved };
}

/**
 * Ajoute une période adjacente à `licenseId`. Le début n'est pas transmis :
 * l'API le fixe à la fin de la période précédente et refuse chevauchement (409),
 * période suspendue, fin non postérieure ou rétroactivité (422).
 */
export async function renewLicenseAction(
  clientId: string,
  licenseId: string,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const kind = field(formData, "kind") === "trial" ? "trial" : "paid";
  const { response, error } = await (await api()).POST(
    "/api/v1/platform/module-clients/{client_id}/licenses/{license_id}/renewals",
    {
      params: { path: { client_id: clientId, license_id: licenseId } },
      body: { ends_on: field(formData, "ends_on"), kind, reason: field(formData, "reason") },
    },
  );
  if (!response.ok) return failure(error);
  refresh();
  const t = await actionDictionary();
  return { status: "success", message: t.common.saved };
}

/** Entier positif ou nul saisi en chiffres ; vide = null (illimité) ; sinon NaN. */
function limit(formData: FormData, name: string): number | null {
  const value = field(formData, name);
  if (value === "") return null;
  return /^\d{1,10}$/.test(value) ? Number(value) : Number.NaN;
}

/**
 * Publie une version d'offre (C03) : modules et plafonds, sans prix. Une version
 * déjà publiée est refusée (409) ; l'API contrôle aussi modules livrés et prérequis.
 */
export async function publishOfferAction(_: ActionState, formData: FormData): Promise<ActionState> {
  const t = await actionDictionary();
  const version = field(formData, "version");
  const activeDossiers = limit(formData, "active_dossiers");
  const collaborators = limit(formData, "collaborators");
  if (!/^[1-9]\d{0,9}$/.test(version) || Number.isNaN(activeDossiers) || Number.isNaN(collaborators)) {
    return { status: "error", message: t.licenses.invalidNumber };
  }
  const modules = formData
    .getAll("modules")
    .filter((value): value is string => typeof value === "string");
  const { response, error } = await (await api()).POST("/api/v1/platform/commercial-offers", {
    body: {
      code: field(formData, "code"),
      version: Number(version),
      // Valeurs du formulaire transmises telles quelles : l'API refuse un module inconnu.
      modules: modules as never,
      active_dossiers: activeDossiers,
      collaborators,
    },
  });
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: t.common.saved };
}

/**
 * Première attribution d'une période (C03) sur une version publiée. L'API refuse
 * chevauchement (409), début passé ou fin non postérieure (422) ; aucun module
 * n'est activé et aucun paiement n'est enregistré.
 */
export async function createLicenseAction(
  clientId: string,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const t = await actionDictionary();
  const offer = parseOfferValue(field(formData, "offer"));
  if (offer === null) return { status: "error", message: t.licenses.offerRequired };
  const kind = field(formData, "kind") === "paid" ? "paid" : "trial";
  const { response, error } = await (await api()).POST(
    "/api/v1/platform/module-clients/{client_id}/licenses",
    {
      params: { path: { client_id: clientId } },
      body: {
        offer_code: offer.code,
        offer_version: offer.version,
        kind,
        starts_on: field(formData, "starts_on"),
        ends_on: field(formData, "ends_on"),
        reason: field(formData, "reason"),
      },
    },
  );
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: t.common.saved };
}
