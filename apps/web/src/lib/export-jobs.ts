/**
 * Exports préparés en tâche de fond (L16b) : fonctions pures partagées par la page
 * de suivi, le bouton de préparation et la route de téléchargement.
 */

import type { ExportKind } from "@/lib/exports";

/** Types d'export que le worker sait préparer (API L16a). */
export const BACKGROUND_KINDS = ["balance", "grand-livre", "ecritures", "etats-financiers", "tft"] as const;
export type BackgroundKind = (typeof BACKGROUND_KINDS)[number];

export type ExportJobStatus = "queued" | "running" | "succeeded" | "failed" | "expired";

export function isBackgroundKind(kind: ExportKind | string): kind is BackgroundKind {
  return (BACKGROUND_KINDS as readonly string[]).includes(kind);
}

/** Une préparation est en cours : la page se rafraîchit d'elle-même. */
export function hasActiveJob(items: readonly { status: ExportJobStatus }[]): boolean {
  return items.some((item) => item.status === "queued" || item.status === "running");
}

/** Fichier téléchargeable : terminé et non expiré à l'instant `now`. */
export function isDownloadable(job: { status: ExportJobStatus; expires_at: string | null }, now: Date): boolean {
  return job.status === "succeeded" && job.expires_at !== null && new Date(job.expires_at) > now;
}

/** Taille lisible, en entiers (octets, Ko, Mo), sans arithmétique flottante. */
export function formatSize(bytes: number, english: boolean): string {
  const unit = english ? ["B", "KB", "MB"] : ["o", "Ko", "Mo"];
  if (bytes < 1024) return `${bytes} ${unit[0]}`;
  if (bytes < 1024 * 1024) return `${Math.ceil(bytes / 1024)} ${unit[1]}`;
  // Un chiffre après la virgule, calculé en dixièmes entiers.
  const tenths = Math.ceil((bytes * 10) / (1024 * 1024));
  const whole = Math.floor(tenths / 10);
  const decimal = tenths % 10;
  return `${whole}${english ? "." : ","}${decimal} ${unit[2]}`;
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const DATE = /^\d{4}-\d{2}-\d{2}$/;

export type ExportJobBody = {
  kind: BackgroundKind;
  file_format: "pdf" | "xlsx";
  fiscal_year_id: string;
  date_from?: string;
  date_to?: string;
  account_id?: string;
};

/** Corps de la demande à partir du formulaire ; null si un champ est invalide. */
export function exportJobBody(values: {
  kind: string;
  format: string;
  fiscalYearId: string;
  dateFrom: string;
  dateTo: string;
  accountId: string;
}): ExportJobBody | null {
  if (!isBackgroundKind(values.kind)) return null;
  if (values.format !== "pdf" && values.format !== "xlsx") return null;
  if (!UUID.test(values.fiscalYearId)) return null;
  const body: ExportJobBody = { kind: values.kind, file_format: values.format, fiscal_year_id: values.fiscalYearId };
  if (values.dateFrom) {
    if (!DATE.test(values.dateFrom)) return null;
    body.date_from = values.dateFrom;
  }
  if (values.dateTo) {
    if (!DATE.test(values.dateTo)) return null;
    body.date_to = values.dateTo;
  }
  if (values.accountId) {
    if (values.kind !== "grand-livre" || !UUID.test(values.accountId)) return null;
    body.account_id = values.accountId;
  }
  return body;
}

export function isJobId(value: string): boolean {
  return UUID.test(value);
}
