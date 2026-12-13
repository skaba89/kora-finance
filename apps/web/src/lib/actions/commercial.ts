"use server";

import { refresh } from "next/cache";
import { redirect } from "next/navigation";

import { api } from "@/lib/api/server";
import { parseOfferValue } from "@/lib/commercial";
import { en } from "@/lib/i18n/en";

import type { ActionState } from "./state";
import { actionDictionary, failure, field } from "./support";

/**
 * Périmètres commerciaux (administration plateforme) et archivage d'un dossier
 * (P05-C). L'API reste l'autorité : droits, quotas et verrous y sont vérifiés.
 */

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

async function saved(message?: string): Promise<ActionState> {
  refresh();
  return { status: "success", message: message ?? (await actionDictionary()).common.saved };
}

async function invalid(french: string, english: string): Promise<ActionState> {
  return { status: "error", message: (await actionDictionary()) === en ? english : french };
}

export async function switchArchiveAction(
  companyId: string,
  target: "archive" | "reactivation",
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const client = await api();
  const options = {
    params: { path: { company_id: companyId } },
    body: { reason: field(formData, "reason") },
  };
  const { error, response } = target === "archive"
    ? await client.POST("/api/v1/companies/{company_id}/archive", options)
    : await client.POST("/api/v1/companies/{company_id}/reactivation", options);
  if (!response.ok) return failure(error);
  const t = await actionDictionary();
  return saved(target === "archive" ? t.archive.archived : t.archive.reactivated);
}

export async function openScopeAction(
  kind: "firm" | "company",
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const offer = parseOfferValue(field(formData, "offer"));
  const holder = field(formData, "holder_id");
  if (!offer || !UUID.test(holder)) {
    return invalid("Choisissez un titulaire et une offre.", "Choose a holder and a plan.");
  }
  const { data, error } = await (await api()).POST("/api/v1/platform/commercial-scopes", {
    body: {
      kind,
      holder_id: holder,
      offer_code: offer.code,
      offer_version: offer.version,
      starts_on: field(formData, "starts_on"),
      ends_on: field(formData, "ends_on"),
      reason: field(formData, "reason"),
    },
  });
  if (!data) return failure(error);
  redirect(`/administration/abonnements/${data.id}`);
}

export async function changeScopeOfferAction(
  scopeId: string,
  expected: { code: string; version: number },
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const offer = parseOfferValue(field(formData, "offer"));
  if (!offer) return invalid("Choisissez une offre.", "Choose a plan.");
  const { error, response } = await (await api()).PUT(
    "/api/v1/platform/commercial-scopes/{scope_id}/offer",
    {
      params: { path: { scope_id: scopeId } },
      body: {
        offer_code: offer.code,
        offer_version: offer.version,
        expected_offer_code: expected.code,
        expected_offer_version: expected.version,
        reason: field(formData, "reason"),
      },
    },
  );
  // Un dépassement n'empêche pas le changement : l'alerte s'affiche sur la page.
  return response.ok ? saved() : failure(error);
}

export async function changeScopeEndDateAction(
  scopeId: string,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const { error, response } = await (await api()).PUT(
    "/api/v1/platform/commercial-scopes/{scope_id}/end-date",
    {
      params: { path: { scope_id: scopeId } },
      body: { ends_on: field(formData, "ends_on"), reason: field(formData, "reason") },
    },
  );
  return response.ok ? saved() : failure(error);
}

export async function closeScopeAction(
  scopeId: string,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const { error, response } = await (await api()).POST(
    "/api/v1/platform/commercial-scopes/{scope_id}/closure",
    { params: { path: { scope_id: scopeId } }, body: { reason: field(formData, "reason") } },
  );
  return response.ok ? saved() : failure(error);
}

export async function attachDossierAction(
  scopeId: string,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const company = field(formData, "company_id");
  if (!UUID.test(company)) return invalid("Choisissez un dossier.", "Choose a company.");
  const { error, response } = await (await api()).POST(
    "/api/v1/platform/commercial-scopes/{scope_id}/dossiers",
    {
      params: { path: { scope_id: scopeId } },
      body: { company_id: company, reason: field(formData, "reason") },
    },
  );
  return response.ok ? saved() : failure(error);
}

export async function detachDossierAction(
  scopeId: string,
  companyId: string,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const { error, response } = await (await api()).POST(
    "/api/v1/platform/commercial-scopes/{scope_id}/dossiers/{dossier_id}/detachment",
    {
      params: { path: { scope_id: scopeId, dossier_id: companyId } },
      body: { reason: field(formData, "reason") },
    },
  );
  return response.ok ? saved() : failure(error);
}
