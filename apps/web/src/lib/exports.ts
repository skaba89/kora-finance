/**
 * Téléchargements : correspondance entre l'URL visible (/dossiers/{id}/exports/{type})
 * et la route de l'API, et liste blanche des paramètres transmis.
 */

export const EXPORT_KINDS = {
  balance: "/api/v1/companies/{company_id}/exports/trial-balance",
  "grand-livre": "/api/v1/companies/{company_id}/exports/ledger",
  ecritures: "/api/v1/companies/{company_id}/exports/entries",
  "etats-financiers": "/api/v1/companies/{company_id}/exports/financial-statements",
  tft: "/api/v1/companies/{company_id}/exports/cash-flow-statement",
  "previsions-tresorerie": "/api/v1/companies/{company_id}/cashflow/forecast/export",
  "balance-agee": "/api/v1/companies/{company_id}/receivables/aging/export",
  budget: "/api/v1/companies/{company_id}/exports/budget",
  analytique: "/api/v1/companies/{company_id}/exports/analytic",
  "analytique-axe": "/api/v1/companies/{company_id}/exports/analytic-axis",
  amortissements: "/api/v1/companies/{company_id}/exports/fixed-assets/{asset_id}/depreciation-schedule",
  "bulletin-paie": "/api/v1/companies/{company_id}/payroll/payslips/{slip_id}/export",
  "journal-paie": "/api/v1/companies/{company_id}/payroll/runs/{run_id}/journal/export",
} as const;

export type ExportKind = keyof typeof EXPORT_KINDS;
export type ExportFormat = "pdf" | "xlsx";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const DATE = /^\d{4}-\d{2}-\d{2}$/;

export function isExportKind(value: string): value is ExportKind {
  return Object.hasOwn(EXPORT_KINDS, value);
}

export type ExportQuery = {
  format: ExportFormat;
  fiscal_year_id: string;
  date_from?: string;
  date_to?: string;
  account_id?: string;
};

/** Marge par axe analytique (P07-C) : un seul axe, valeurs facultatives. */
export type AxisExportQuery = ExportQuery & { axis_id: string; value_id?: string[] };

export type PrevisionsExportQuery = {
  format: ExportFormat;
  horizon: 30 | 60 | 90;
  scenario: "OPTIMISTE" | "NEUTRE" | "PRUDENT";
};

/** Balance âgée clients (lot B-4) : situation à une date arbitraire. */
export type AgingExportQuery = {
  format: ExportFormat;
  as_of?: string;
};

const HORIZONS = new Set(["30", "60", "90"]);
const SCENARIOS = new Set(["OPTIMISTE", "NEUTRE", "PRUDENT"]);

/** Paramètres validés ; null si la demande est incomplète ou invalide. */
export function exportQuery(
  kind: ExportKind,
  params: URLSearchParams,
): ExportQuery | AxisExportQuery | PrevisionsExportQuery | AgingExportQuery | null {
  const format = params.get("format");
  if (format !== "pdf" && format !== "xlsx") return null;
  if (kind === "amortissements") {
    // L'immobilisation est un paramètre de chemin (exportPath) ; seul le format passe en requête.
    return UUID.test(params.get("immobilisation") ?? "") ? { format } : null;
  }
  // Paie simulée (P17) : le document est un paramètre de chemin ; bulletin en PDF seulement.
  if (kind === "bulletin-paie") return format === "pdf" && UUID.test(params.get("bulletin") ?? "") ? { format } : null;
  if (kind === "journal-paie") return UUID.test(params.get("lot") ?? "") ? { format } : null;
  if (kind === "balance-agee") {
    const query: AgingExportQuery = { format };
    const asOf = params.get("au_jour");
    if (asOf && DATE.test(asOf)) query.as_of = asOf;
    // L'exercice ne s'applique pas à la balance âgée : ignoré, non reconnu.
    return query;
  }
  if (kind === "previsions-tresorerie") {
    const horizon = params.get("horizon") ?? "";
    const scenario = params.get("scenario") ?? "";
    if (!HORIZONS.has(horizon) || !SCENARIOS.has(scenario)) return null;
    return { format, horizon: Number(horizon) as 30 | 60 | 90, scenario: scenario as PrevisionsExportQuery["scenario"] };
  }
  const fiscalYear = params.get("exercice") ?? "";
  if (!UUID.test(fiscalYear)) return null;
  const query: ExportQuery = { format, fiscal_year_id: fiscalYear };
  // Suivi budgétaire (V07c) : exercice entier, aucune période ni compte transmis.
  // Analytique (V08c) : totaux par centre sur l'exercice entier, même contrat.
  if (kind === "budget" || kind === "analytique") return query;
  const from = params.get("du");
  const to = params.get("au");
  const account = params.get("compte_id");
  if (from && DATE.test(from)) query.date_from = from;
  if (to && DATE.test(to)) query.date_to = to;
  if (kind === "analytique-axe") {
    const axis = params.get("axe") ?? "";
    const values = params.getAll("valeur");
    // Une valeur illisible est refusée : l'ignorer élargirait le filtre demandé.
    if (!UUID.test(axis) || values.length > 200 || !values.every((value) => UUID.test(value))) return null;
    return { ...query, axis_id: axis, ...(values.length > 0 ? { value_id: values } : {}) };
  }
  if (account && UUID.test(account)) query.account_id = account;
  return query;
}

/** Lien de téléchargement (paramètres en français, comme les pages). */
export function exportHref(
  companyId: string,
  kind: ExportKind,
  format: ExportFormat,
  params: { fiscalYearId: string; dateFrom?: string; dateTo?: string; accountId?: string },
): string {
  const search = new URLSearchParams({ format, exercice: params.fiscalYearId });
  if (params.dateFrom) search.set("du", params.dateFrom);
  if (params.dateTo) search.set("au", params.dateTo);
  if (params.accountId) search.set("compte_id", params.accountId);
  return `/dossiers/${companyId}/exports/${kind}?${search.toString()}`;
}

/** Lien de téléchargement de la marge d'un axe analytique (P07-C). */
export function axisExportHref(
  companyId: string,
  format: ExportFormat,
  params: { fiscalYearId: string; axisId: string; dateFrom: string; dateTo: string; valueIds: string[] },
): string {
  const search = new URLSearchParams({ format, exercice: params.fiscalYearId, axe: params.axisId, du: params.dateFrom, au: params.dateTo });
  for (const value of params.valueIds) search.append("valeur", value);
  return `/dossiers/${companyId}/exports/analytique-axe?${search.toString()}`;
}

/** Lien de téléchargement de la balance âgée clients (lot B-4). */
export function agingExportHref(companyId: string, format: ExportFormat, asOf?: string): string {
  const search = new URLSearchParams({ format });
  if (asOf) search.set("au_jour", asOf);
  return `/dossiers/${companyId}/exports/balance-agee?${search.toString()}`;
}

/** Lien de téléchargement de la prévision de trésorerie (Phase 3E). */
export function previsionsExportHref(
  companyId: string,
  format: ExportFormat,
  horizon: 30 | 60 | 90,
  scenario: "OPTIMISTE" | "NEUTRE" | "PRUDENT",
): string {
  const search = new URLSearchParams({ format, horizon: String(horizon), scenario });
  return `/dossiers/${companyId}/exports/previsions-tresorerie?${search.toString()}`;
}

type ExportPath = { company_id: string; asset_id?: string; slip_id?: string; run_id?: string };

/** Paramètres de chemin de l'API : dossier, et ressource pour l'échéancier (V09c) ou la paie (P17). */
export function exportPath(kind: ExportKind, companyId: string, params: URLSearchParams): ExportPath {
  if (kind === "bulletin-paie") return { company_id: companyId, slip_id: params.get("bulletin") ?? "" };
  if (kind === "journal-paie") return { company_id: companyId, run_id: params.get("lot") ?? "" };
  if (kind === "amortissements") return { company_id: companyId, asset_id: params.get("immobilisation") ?? "" };
  return { company_id: companyId };
}

/** Lien de téléchargement de l'échéancier d'amortissement d'une immobilisation (V09c). */
export function depreciationExportHref(companyId: string, format: ExportFormat, assetId: string): string {
  const search = new URLSearchParams({ format, immobilisation: assetId });
  return `/dossiers/${companyId}/exports/amortissements?${search.toString()}`;
}

/** Bulletin de paie simulé (P17), en PDF. */
export function payslipExportHref(companyId: string, slipId: string): string {
  return `/dossiers/${companyId}/exports/bulletin-paie?${new URLSearchParams({ format: "pdf", bulletin: slipId }).toString()}`;
}

/** Journal de paie simulé d'un lot (P17). */
export function payrollJournalExportHref(companyId: string, format: ExportFormat, runId: string): string {
  return `/dossiers/${companyId}/exports/journal-paie?${new URLSearchParams({ format, lot: runId }).toString()}`;
}
