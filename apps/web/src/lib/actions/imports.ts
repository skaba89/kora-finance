"use server";

import { api, toApiError } from "@/lib/api/server";
import type { components } from "@/lib/api/schema";
import type { ImportJob, JobRead } from "@/lib/import-jobs";
import { actionDictionary, field } from "./support";

export type ImportState =
  | { status: "idle" }
  | { status: "error"; message: string }
  // Fichier déposé, précontrôle confié au worker (lot L2) : suivi par le navigateur.
  | { status: "started"; batchId: string; jobId: string; expiresAt: string }
  | {
      status: "success";
      report: components["schemas"]["ImportReportOut"];
      expiresAt: string;
      batchId: string;
    };

export type ImportIssuesPage =
  | { status: "error"; message: string }
  | {
      status: "success";
      issues: components["schemas"]["ImportIssueOut"][];
      hasMore: boolean;
    };

export type ImportConfirmState =
  | { status: "idle" }
  | { status: "error"; message: string }
  | {
      status: "success";
      confirmation: components["schemas"]["ImportConfirmationOut"];
    };

export type ImportCancelState =
  | { status: "idle" }
  | { status: "error"; message: string }
  | {
      status: "success";
      cancellation: components["schemas"]["ImportCancellationOut"];
    };

export async function cancelImportAction(
  companyId: string,
  batchId: string,
): Promise<ImportCancelState> {
  const t = await actionDictionary();
  const client = await api();
  // Annulation definitive : le depot disparait, les brouillons encore presents
  // sont supprimes ; une ecriture deja validee est refusee (409).
  const cancelled = await client.POST(
    "/api/v1/companies/{company_id}/accounting-imports/{batch_id}/cancel",
    { params: { path: { company_id: companyId, batch_id: batchId } } },
  );
  if (!cancelled.response.ok || !cancelled.data) {
    return { status: "error", message: toApiError(cancelled.error, t.common.unexpectedError).detail };
  }
  return { status: "success", cancellation: cancelled.data };
}

export async function confirmImportAction(
  companyId: string,
  batchId: string,
): Promise<ImportConfirmState> {
  const t = await actionDictionary();
  const client = await api();
  // Une seule confirmation possible côté API : un double appel est refusé
  // (409) et aucun brouillon ne peut être dupliqué.
  const confirmed = await client.POST(
    "/api/v1/companies/{company_id}/accounting-imports/{batch_id}/confirm",
    { params: { path: { company_id: companyId, batch_id: batchId } } },
  );
  if (!confirmed.response.ok || !confirmed.data) {
    return { status: "error", message: toApiError(confirmed.error, t.common.unexpectedError).detail };
  }
  return { status: "success", confirmation: confirmed.data };
}

export async function precheckImportAction(
  companyId: string,
  _: ImportState,
  formData: FormData,
): Promise<ImportState> {
  const t = await actionDictionary();
  const fail = (message: string): ImportState => ({ status: "error", message });
  const file = formData.get("file");
  if (!(file instanceof File) || file.size === 0) return fail(t.imports.noFile);
  if (file.size > 10 * 1024 * 1024) return fail(t.imports.tooLarge);
  const format = field(formData, "format");
  const delimiter = field(formData, "delimiter");
  if (format !== "csv" && format !== "fec" && format !== "xlsx") return fail(t.imports.invalidOptions);
  if (delimiter !== "pipe" && delimiter !== "tab") return fail(t.imports.invalidOptions);
  const client = await api();
  const upload = await client.POST("/api/v1/companies/{company_id}/accounting-imports", {
    params: { path: { company_id: companyId }, query: { file_format: format, source_currency: "GNF", fec_delimiter: format === "fec" && delimiter === "tab" ? "\t" : "|" } },
    body: (await file.arrayBuffer()) as unknown as string,
    bodySerializer: (body: unknown) => body as ArrayBuffer,
    headers: { "Content-Type": "application/octet-stream" },
  });
  if (!upload.response.ok || !upload.data) return fail(toApiError(upload.error, t.common.unexpectedError).detail);
  // Précontrôle en tâche de fond : un fichier de 100 000 lignes dépasse le délai d'une requête.
  const job = await client.POST("/api/v1/companies/{company_id}/accounting-imports/{batch_id}/jobs", {
    params: { path: { company_id: companyId, batch_id: upload.data.id } },
    body: { kind: "precheck" },
  });
  if (!job.response.ok || !job.data) return fail(toApiError(job.error, t.common.unexpectedError).detail);
  return { status: "started", batchId: upload.data.id, jobId: job.data.id, expiresAt: upload.data.expires_at };
}

export type ImportJobStart = { status: "success"; job: ImportJob } | { status: "error"; message: string };

/** Lance la confirmation (brouillons) ou la validation en masse en tâche de fond. */
export async function startImportJobAction(
  companyId: string,
  batchId: string,
  kind: "confirm" | "post",
): Promise<ImportJobStart> {
  const t = await actionDictionary();
  const client = await api();
  const path = { company_id: companyId, batch_id: batchId };
  const started = kind === "post"
    ? await client.POST("/api/v1/companies/{company_id}/accounting-imports/{batch_id}/post-job", { params: { path } })
    : await client.POST("/api/v1/companies/{company_id}/accounting-imports/{batch_id}/jobs", { params: { path }, body: { kind } });
  if (!started.response.ok || !started.data) {
    return { status: "error", message: toApiError(started.error, t.common.unexpectedError).detail };
  }
  return { status: "success", job: started.data };
}

export async function readImportJobAction(companyId: string, batchId: string, jobId: string): Promise<JobRead> {
  const t = await actionDictionary();
  const read = await (await api()).GET("/api/v1/companies/{company_id}/accounting-imports/{batch_id}/jobs/{job_id}", {
    params: { path: { company_id: companyId, batch_id: batchId, job_id: jobId } },
  });
  if (!read.response.ok || !read.data) {
    return { status: "error", message: toApiError(read.error, t.common.unexpectedError).detail };
  }
  return { status: "success", job: read.data };
}

export type ImportReportRead =
  | { status: "success"; report: components["schemas"]["ImportReportOut"] }
  | { status: "error"; message: string };

/** Rapport persisté par le précontrôle, relu sans recharger le fichier. */
export async function readImportReportAction(companyId: string, batchId: string): Promise<ImportReportRead> {
  const t = await actionDictionary();
  const page = await (await api()).GET("/api/v1/companies/{company_id}/accounting-imports/{batch_id}/precheck", {
    params: { path: { company_id: companyId, batch_id: batchId }, query: { limit: 200, offset: 0 } },
  });
  if (!page.response.ok || !page.data) {
    return { status: "error", message: toApiError(page.error, t.common.unexpectedError).detail };
  }
  const { rows, entries, debit, credit, valid, issue_count, issues } = page.data;
  return { status: "success", report: { rows, entries, debit, credit, valid, issue_count, issues } };
}

export async function loadMoreIssuesAction(
  companyId: string,
  batchId: string,
  offset: number,
): Promise<ImportIssuesPage> {
  const t = await actionDictionary();
  const client = await api();
  // Le rapport persisté est relu par pages : le fichier source n'est jamais
  // rechargé ni redéchiffré pour consulter des anomalies déjà contrôlées.
  const page = await client.GET(
    "/api/v1/companies/{company_id}/accounting-imports/{batch_id}/precheck",
    { params: { path: { company_id: companyId, batch_id: batchId }, query: { limit: 200, offset } } },
  );
  if (!page.response.ok || !page.data) {
    return { status: "error", message: toApiError(page.error, t.common.unexpectedError).detail };
  }
  return { status: "success", issues: page.data.issues, hasMore: page.data.has_more };
}
