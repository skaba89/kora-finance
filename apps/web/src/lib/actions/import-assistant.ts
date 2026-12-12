"use server";

import { refresh } from "next/cache";

import { api, toApiError } from "@/lib/api/server";
import type { components } from "@/lib/api/schema";
import type { Delimiter, Encoding, Inspection, Kind, MappingConfig, MappingProfile, Simulation } from "@/lib/import-mapping";
import { actionDictionary } from "./support";

type Failure = { status: "error"; message: string; errors: string[]; expired: boolean };
type Result<T> = Failure | ({ status: "success" } & T);

export type Opening = components["schemas"]["OpeningRequest"];
export type ReadOptions = {
  encoding: Encoding | null;
  delimiter: Delimiter | null;
  sheet: number;
  header_row: number | null;
};

/** `expired` : le fichier déposé n'existe plus, il faut le déposer à nouveau. */
async function fail(error: unknown, status?: number): Promise<Failure> {
  const t = await actionDictionary();
  const { detail, errors } = toApiError(error, t.common.unexpectedError);
  return {
    status: "error",
    message: detail,
    errors: (errors ?? []).map((message) => message.replace(/^Value error, /, "")),
    expired: status === 404,
  };
}

async function inspect(companyId: string, sourceId: string, kind: Kind, read: ReadOptions | null) {
  const client = await api();
  return client.POST("/api/v1/companies/{company_id}/accounting-import-assistant/sources/{source_id}/inspection", {
    params: { path: { company_id: companyId, source_id: sourceId } },
    body: { kind, sheet: 0, ...read },
  });
}

/** Dépose le fichier d'origine, chiffré par l'API, puis en propose une lecture. */
export async function depositSourceAction(
  companyId: string,
  kind: Kind,
  data: FormData,
): Promise<Result<{ sourceId: string; inspection: Inspection }>> {
  const t = await actionDictionary();
  const file = data.get("file");
  const refuse = (message: string): Failure => ({ status: "error", message, errors: [], expired: false });
  if (!(file instanceof File) || file.size === 0) return refuse(t.imports.noFile);
  if (file.size > 10 * 1024 * 1024) return refuse(t.imports.tooLarge);
  const extension = file.name.toLowerCase().split(".").at(-1);
  if (extension !== "xlsx" && extension !== "csv" && extension !== "txt") return refuse(t.imports.assistant.unsupportedFile);
  const client = await api();
  const upload = await client.POST("/api/v1/companies/{company_id}/accounting-import-assistant/sources", {
    params: { path: { company_id: companyId }, query: { file_format: extension === "xlsx" ? "xlsx" : "csv" } },
    body: (await file.arrayBuffer()) as unknown as string,
    bodySerializer: (body: unknown) => body as ArrayBuffer,
    headers: { "Content-Type": "application/octet-stream" },
  });
  if (!upload.response.ok || !upload.data) return fail(upload.error);
  const found = await inspect(companyId, upload.data.id, kind, null);
  if (!found.response.ok || !found.data) return fail(found.error, found.response.status);
  return { status: "success", sourceId: upload.data.id, inspection: found.data };
}

export async function inspectSourceAction(
  companyId: string,
  sourceId: string,
  kind: Kind,
  read: ReadOptions,
): Promise<Result<{ inspection: Inspection }>> {
  const found = await inspect(companyId, sourceId, kind, read);
  if (!found.response.ok || !found.data) return fail(found.error, found.response.status);
  return { status: "success", inspection: found.data };
}

export async function simulateSourceAction(
  companyId: string,
  sourceId: string,
  config: MappingConfig,
  opening: Opening | null,
): Promise<Result<{ simulation: Simulation }>> {
  const client = await api();
  const result = await client.POST(
    "/api/v1/companies/{company_id}/accounting-import-assistant/sources/{source_id}/simulation",
    { params: { path: { company_id: companyId, source_id: sourceId } }, body: { config, opening } },
  );
  if (!result.response.ok || !result.data) return fail(result.error, result.response.status);
  return { status: "success", simulation: result.data };
}

/** Dépose la sortie de la correspondance, puis la précontrôle par le circuit existant. */
export async function stageMappingAction(
  companyId: string,
  sourceId: string,
  config: MappingConfig,
  opening: Opening | null,
  profileId: string | null,
  acknowledged: boolean,
): Promise<Result<{ batchId: string; expiresAt: string; report: components["schemas"]["ImportReportOut"] }>> {
  const client = await api();
  const staged = await client.POST(
    "/api/v1/companies/{company_id}/accounting-import-assistant/sources/{source_id}/mapping",
    {
      params: { path: { company_id: companyId, source_id: sourceId } },
      body: { config, opening, profile_id: profileId, acknowledge_warnings: acknowledged },
    },
  );
  if (!staged.response.ok || !staged.data) return fail(staged.error, staged.response.status);
  const check = await client.POST("/api/v1/companies/{company_id}/accounting-imports/{batch_id}/precheck", {
    params: { path: { company_id: companyId, batch_id: staged.data.id } },
  });
  if (!check.response.ok || !check.data) return fail(check.error);
  return { status: "success", batchId: staged.data.id, expiresAt: staged.data.expires_at, report: check.data };
}

/** Crée un profil, ou met à jour celui qui est appliqué (version attendue vérifiée). */
export async function saveProfileAction(
  companyId: string,
  name: string,
  config: MappingConfig,
  existing: { id: string; version: number } | null,
): Promise<Result<{ profile: MappingProfile }>> {
  const client = await api();
  const result = existing
    ? await client.PUT("/api/v1/companies/{company_id}/accounting-import-assistant/profiles/{profile_id}", {
        params: { path: { company_id: companyId, profile_id: existing.id } },
        body: { name, config, expected_version: existing.version },
      })
    : await client.POST("/api/v1/companies/{company_id}/accounting-import-assistant/profiles", {
        params: { path: { company_id: companyId } },
        body: { name, config },
      });
  if (!result.response.ok || !result.data) return fail(result.error);
  refresh();
  return { status: "success", profile: result.data };
}

export async function deleteProfileAction(companyId: string, profileId: string): Promise<Result<object>> {
  const client = await api();
  const result = await client.DELETE("/api/v1/companies/{company_id}/accounting-import-assistant/profiles/{profile_id}", {
    params: { path: { company_id: companyId, profile_id: profileId } },
  });
  if (!result.response.ok) return fail(result.error);
  refresh();
  return { status: "success" };
}
