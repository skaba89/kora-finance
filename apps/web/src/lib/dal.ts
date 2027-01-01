import "server-only";

import { cache } from "react";

import { api, read } from "@/lib/api/server";
import { TREASURY_PAGE_SIZE } from "@/lib/treasury-pages";

/**
 * Couche d'accès aux données (lecture). Chaque lecture passe par l'API, qui applique
 * l'authentification, les permissions et l'isolation des dossiers : le frontend ne
 * fait que masquer ce que l'utilisateur ne peut pas faire.
 * `cache` évite les appels en double dans un même rendu.
 */

export const getCurrentUser = cache(async () => read((await api()).GET("/api/v1/auth/me")));

export const getCompanies = cache(async () => read((await api()).GET("/api/v1/companies")));

/** Moteur IA réellement utilisé (Claude ou passerelle DSIG), nommé avant tout envoi. */
export const getAiEngine = cache(
  async () => (await read((await api()).GET("/api/v1/ai/engine"))).engine,
);

/** Cabinets accessibles à l'utilisateur (rôle appliqué par l'API). */
export const getFirms = cache(async () => read((await api()).GET("/api/v1/firms")));

/** Vue autorisée des dossiers d'un cabinet, filtrée côté API par affectation. */
export async function getFirmPortfolio(firmId: string) {
  return read(
    (await api()).GET("/api/v1/firms/{firm_id}/portfolio", {
      params: { path: { firm_id: firmId } },
    }),
  );
}

/** Seul un administrateur du cabinet peut accéder à cette liste. */
export async function getFirmMembers(firmId: string) {
  return read(
    (await api()).GET("/api/v1/firms/{firm_id}/members", {
      params: { path: { firm_id: firmId } },
    }),
  );
}

/** Affectations existantes, lecture exclusivement autorisée aux administrateurs. */
export async function getFirmAssignments(firmId: string) {
  return read(
    (await api()).GET("/api/v1/firms/{firm_id}/assignments", {
      params: { path: { firm_id: firmId } },
    }),
  );
}


/** D2-b : situation de licence du dossier (bandeau), sans prix ni effet sur les droits. */
export const getLicenseStanding = cache(async (companyId: string) =>
  read(
    (await api()).GET("/api/v1/companies/{company_id}/license-standing", {
      params: { path: { company_id: companyId } },
    }),
  ),
);

export const getFiscalYearCoverage = cache(async (companyId: string) =>
  read(
    (await api()).GET("/api/v1/companies/{company_id}/fiscal-years/coverage", {
      params: { path: { company_id: companyId } },
    }),
  ),
);

export const getCompany = cache(async (companyId: string) =>
  read(
    (await api()).GET("/api/v1/companies/{company_id}", {
      params: { path: { company_id: companyId } },
    }),
  ),
);

export async function getModuleCapabilities(companyId: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/module-capabilities", {
      params: { path: { company_id: companyId } },
    }),
  );
}

export async function getFiscalYears(companyId: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/fiscal-years", {
      params: { path: { company_id: companyId } },
    }),
  );
}

export async function getAccounts(
  companyId: string,
  query: { q?: string; class?: number; active_only?: boolean; limit: number; offset: number },
) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/accounts", {
      params: { path: { company_id: companyId }, query },
    }),
  );
}

export async function getTaxRates(companyId: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/tax-rates", {
      params: { path: { company_id: companyId } },
    }),
  );
}

export async function getMembers(companyId: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/members", {
      params: { path: { company_id: companyId } },
    }),
  );
}

export async function getInvitations(companyId: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/invitations", {
      params: { path: { company_id: companyId } },
    }),
  );
}

export async function getJournals(companyId: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/journals", {
      params: { path: { company_id: companyId } },
    }),
  );
}

/** Référentiel des tiers (4A) : clients et fournisseurs, filtrable et paginé. */
export async function getPartners(
  companyId: string,
  query: {
    q?: string;
    kind?: "CLIENT" | "FOURNISSEUR";
    active?: boolean;
    limit: number;
    offset: number;
  },
) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/partners", {
      params: { path: { company_id: companyId }, query },
    }),
  );
}

export async function getPartner(companyId: string, partnerId: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/partners/{partner_id}", {
      params: { path: { company_id: companyId, partner_id: partnerId } },
    }),
  );
}

/** Devis, factures et avoirs du dossier (Phase 4B), filtrables et paginés. */
export async function getSalesDocuments(
  companyId: string,
  query: {
    kind?: "quote" | "invoice" | "credit_note";
    status?: "DRAFT" | "SENT" | "ACCEPTED" | "REJECTED" | "ISSUED" | "CANCELLED";
    limit: number;
    offset: number;
  },
) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/sales", {
      params: { path: { company_id: companyId }, query },
    }),
  );
}

/** Comptes financiers du dossier (banques, caisses, Mobile Money) et leurs soldes. */
export async function getTreasuryAccounts(companyId: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/treasury/accounts", {
      params: { path: { company_id: companyId } },
    }),
  );
}

/** Mouvements d'un compte financier (paginés, du plus ancien au plus récent). */
export async function getTreasuryMovements(companyId: string, accountId: string, offset = 0) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/treasury/accounts/{account_id}/movements", {
      params: {
        path: { company_id: companyId, account_id: accountId },
        query: { limit: TREASURY_PAGE_SIZE, offset },
      },
    }),
  );
}

/** Relevés bancaires importés d'un compte (3B), du plus récent au plus ancien. */
export async function getTreasuryStatements(companyId: string, accountId: string, offset = 0) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/treasury/accounts/{account_id}/statements", {
      params: {
        path: { company_id: companyId, account_id: accountId },
        query: { limit: TREASURY_PAGE_SIZE, offset },
      },
    }),
  );
}

/** Lignes d'un relevé importé, dans l'ordre du fichier, doublons signalés. */
export async function getStatementLines(companyId: string, statementId: string, offset = 0) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/treasury/statements/{statement_id}/lines", {
      params: {
        path: { company_id: companyId, statement_id: statementId },
        query: { limit: TREASURY_PAGE_SIZE, offset },
      },
    }),
  );
}

/** Candidats de rapprochement d'une ligne de relevé (3C) : propositions classées,
 * jamais appliquées — la confirmation reste humaine. */
export async function getMatchCandidates(
  companyId: string,
  statementId: string,
  lineId: string,
) {
  return read(
    (await api()).GET(
      "/api/v1/companies/{company_id}/treasury/statements/{statement_id}/lines/{line_id}/candidates",
      { params: { path: { company_id: companyId, statement_id: statementId, line_id: lineId } } },
    ),
  );
}

/** Vue d'ensemble du rapprochement d'un compte financier (3C) : compteurs et écarts. */
export async function getReconciliationOverview(companyId: string, accountId: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/treasury/accounts/{account_id}/reconciliation", {
      params: { path: { company_id: companyId, account_id: accountId } },
    }),
  );
}

/** Tous les comptes actifs (sélecteur de saisie) : quelques centaines, en pages de 200. */
export async function getActiveAccounts(companyId: string) {
  const client = await api();
  const accounts = [];
  for (let offset = 0; ; offset += 200) {
    const page = await read(
      client.GET("/api/v1/companies/{company_id}/accounts", {
        params: { path: { company_id: companyId }, query: { active_only: true, limit: 200, offset } },
      }),
    );
    accounts.push(...page.items);
    if (accounts.length >= page.total || page.items.length === 0) return accounts;
  }
}

export type EntriesQuery = {
  journal_id?: string;
  fiscal_year_id?: string;
  status?: "DRAFT" | "POSTED";
  q?: string;
  limit: number;
  offset: number;
};

export async function getEntries(companyId: string, query: EntriesQuery) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/entries", {
      params: { path: { company_id: companyId }, query },
    }),
  );
}

export async function getEntry(companyId: string, entryId: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/entries/{entry_id}", {
      params: { path: { company_id: companyId, entry_id: entryId } },
    }),
  );
}

export async function getDashboard(companyId: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/dashboard", {
      params: { path: { company_id: companyId } },
    }),
  );
}

export async function getGuidedOptions(companyId: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/guided-entries/options", {
      params: { path: { company_id: companyId } },
    }),
  );
}

export async function getAttachments(companyId: string, entryId: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/entries/{entry_id}/attachments", {
      params: { path: { company_id: companyId, entry_id: entryId } },
    }),
  );
}

export type PeriodQuery = { fiscal_year_id: string; date_from?: string; date_to?: string };

export async function getTrialBalance(
  companyId: string,
  query: PeriodQuery & { class?: number; prefix?: string; include_zero?: boolean },
) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/trial-balance", {
      params: { path: { company_id: companyId }, query },
    }),
  );
}

/** Revue automatique du dossier (L5a) : constats déterministes, en lecture seule. */
export async function getCompanyReview(companyId: string, query: PeriodQuery) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/review", {
      params: { path: { company_id: companyId }, query },
    }),
  );
}

/** Contrôle d'intégrité des données d'un exercice (P2-08), en lecture seule. */
export async function getCompanyIntegrity(companyId: string, fiscalYearId: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/integrity", {
      params: { path: { company_id: companyId }, query: { fiscal_year_id: fiscalYearId } },
    }),
  );
}

/** Derniers passages conservés du contrôle d'intégrité de l'exercice (P2-08b). */
export async function getIntegrityRuns(companyId: string, fiscalYearId: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/integrity/runs", {
      params: { path: { company_id: companyId }, query: { fiscal_year_id: fiscalYearId } },
    }),
  );
}

/** Dernier commentaire de l'IA sur la revue de cette période exacte (7E), ou null. */
export async function getReviewCommentary(companyId: string, query: PeriodQuery) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/ai/review-commentaries/latest", {
      params: { path: { company_id: companyId }, query },
    }),
  );
}

export async function getLedger(
  companyId: string,
  query: PeriodQuery & { account_id: string; limit: number; offset: number },
) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/ledger", {
      params: { path: { company_id: companyId }, query },
    }),
  );
}

export async function getLetterableLines(
  companyId: string,
  query: { account_id: string; status: "open" | "lettered" | "all"; limit: number; offset: number },
) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/lettering/lines", {
      params: { path: { company_id: companyId }, query },
    }),
  );
}

export async function getClosingCheck(companyId: string, fiscalYearId: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/fiscal-years/{fiscal_year_id}/closing-check", {
      params: { path: { company_id: companyId, fiscal_year_id: fiscalYearId } },
    }),
  );
}

export async function getFinancialStatements(companyId: string, query: { fiscal_year_id: string; date_to?: string }) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/financial-statements", {
      params: { path: { company_id: companyId }, query },
    }),
  );
}

export async function getCashFlowStatement(companyId: string, query: { fiscal_year_id: string; date_to?: string }) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/cash-flow-statement", {
      params: { path: { company_id: companyId }, query },
    }),
  );
}

export async function getAuditEvents(companyId: string, limit: number, offset: number) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/audit-events", {
      params: { path: { company_id: companyId }, query: { limit, offset } },
    }),
  );
}

// --- Prévision de trésorerie (Phase 3E) --------------------------------------

export type CashflowQuery = {
  horizon: number;
  scenario: "OPTIMISTE" | "NEUTRE" | "PRUDENT";
  as_of?: string;
};

export async function getCashflowForecast(companyId: string, query: CashflowQuery) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/cashflow/forecast", {
      params: { path: { company_id: companyId }, query },
    }),
  );
}

export async function getCashflowSettings(companyId: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/cashflow/settings", {
      params: { path: { company_id: companyId } },
    }),
  );
}

export async function getCashflowSnapshots(companyId: string, limit = 10) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/cashflow/snapshots", {
      params: { path: { company_id: companyId }, query: { limit } },
    }),
  );
}

export async function getCashflowSnapshot(companyId: string, snapshotId: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/cashflow/snapshots/{snapshot_id}", {
      params: { path: { company_id: companyId, snapshot_id: snapshotId } },
    }),
  );
}

export async function getCashflowVsActual(companyId: string, snapshotId: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/cashflow/snapshots/{snapshot_id}/vs-actual", {
      params: { path: { company_id: companyId, snapshot_id: snapshotId } },
    }),
  );
}

export type Company = Awaited<ReturnType<typeof getCompany>>;

/**
 * Ce que l'écran propose. Un dossier archivé est en lecture seule (l'API refuse toute
 * écriture) : seules les permissions de consultation restent utiles.
 */
export function can(company: Company, permission: string): boolean {
  if (company.company.archived_at !== null && !permission.endsWith(":read")) return false;
  return company.permissions.includes(permission);
}

/** Administre le dossier, même archivé : archivage, consommation, retrait d'accès. */
export function administers(company: Company): boolean {
  return company.permissions.includes("company:update");
}

/** Consommation commerciale (réservée aux administrateurs du dossier). */
export async function getCompanyUsage(companyId: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/commercial-usage", {
      params: { path: { company_id: companyId } },
    }),
  );
}

/** Consommation commerciale du cabinet (réservée à ses administrateurs). */
export async function getFirmUsage(firmId: string) {
  return read(
    (await api()).GET("/api/v1/firms/{firm_id}/commercial-usage", {
      params: { path: { firm_id: firmId } },
    }),
  );
}

/** Règlements clients du dossier (Phase 4C), filtrables et paginés. */
export async function getPurchaseDocuments(
  companyId: string,
  query: {
    kind?: "supplier_invoice" | "supplier_credit_note";
    status?: "DRAFT" | "ISSUED" | "CANCELLED";
    limit: number;
    offset: number;
  },
) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/purchases", {
      params: { path: { company_id: companyId }, query },
    }),
  );
}
/** Bons de commande fournisseurs (L03), filtrables et paginés. */
export async function getPurchaseOrders(
  companyId: string,
  query: {
    status?: "DRAFT" | "SUBMITTED" | "APPROVED" | "REJECTED" | "CANCELLED";
    partner_id?: string;
    q?: string;
    limit: number;
    offset: number;
  },
) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/purchase-orders", {
      params: { path: { company_id: companyId }, query },
    }),
  );
}
/** Budgets de charges (V07) vus par les achats (L04) : réalisé, engagé des bons
 * approuvés, en attente des bons soumis, disponible. */
export async function getPurchaseBudgetCommitments(companyId: string, fiscalYearId?: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/purchase-budget-commitments", {
      params: {
        path: { company_id: companyId },
        query: fiscalYearId ? { fiscal_year_id: fiscalYearId } : {},
      },
    }),
  );
}
/** Règles d'approbation datées des bons de commande (version en vigueur + historique). */
export async function getPurchaseApprovalRules(companyId: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/purchase-approval-rules", {
      params: { path: { company_id: companyId } },
    }),
  );
}
/** Détail d'un bon de commande : lignes, décision et factures issues. */
export async function getPurchaseOrder(companyId: string, orderId: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/purchase-orders/{order_id}", {
      params: { path: { company_id: companyId, order_id: orderId } },
    }),
  );
}
export async function getPurchasePayments(
  companyId: string,
  query: {
    partner_id?: string;
    document_id?: string;
    date_from?: string;
    date_to?: string;
    limit: number;
    offset: number;
  },
) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/purchase-payments", {
      params: { path: { company_id: companyId }, query },
    }),
  );
}
export async function getPayablesAging(companyId: string, asOf?: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/payables/aging", {
      params: {
        path: { company_id: companyId },
        query: asOf ? { as_of: asOf } : undefined,
      },
    }),
  );
}
export async function getSalesPayments(
  companyId: string,
  query: {
    partner_id?: string;
    document_id?: string;
    date_from?: string;
    date_to?: string;
    limit: number;
    offset: number;
  },
) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/payments", {
      params: { path: { company_id: companyId }, query },
    }),
  );
}

/** Balance âgée clients à une date donnée (Phase 4C) : créances par ancienneté. */
export async function getSalesAging(companyId: string, asOf?: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/receivables/aging", {
      params: {
        path: { company_id: companyId },
        query: asOf ? { as_of: asOf } : undefined,
      },
    }),
  );
}

/** Échéanciers clients du dossier (lot B-4) : tranches prévues par facture,
 * statuées au jour présent (réglée, en retard, à venir). */
export async function getSalesSchedules(companyId: string, asOf?: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/receivables/schedules", {
      params: {
        path: { company_id: companyId },
        query: asOf ? { as_of: asOf } : undefined,
      },
    }),
  );
}

/** Indicateurs de recouvrement (lot B-4) : encours, part échue, DSO, taux de
 * recouvrement et top débiteurs — calculés en lecture au jour demandé. */
export async function getSalesKpis(companyId: string, asOf?: string, lookbackDays?: number) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/receivables/kpis", {
      params: {
        path: { company_id: companyId },
        query: {
          ...(asOf ? { as_of: asOf } : {}),
          ...(lookbackDays ? { lookback_days: lookbackDays } : {}),
        },
      },
    }),
  );
}

/** Factures échues candidates à la relance (Phase 4D) : retard en jours,
 * historique et adresse email du tier. */
export async function getSalesOverdue(companyId: string, asOf?: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/receivables/overdue", {
      params: {
        path: { company_id: companyId },
        query: asOf ? { as_of: asOf } : undefined,
      },
    }),
  );
}

/** Historique immuable des relances de factures échues (Phase 4D). */
export async function getSalesReminders(
  companyId: string,
  query?: { document_id?: string; limit?: number; offset?: number },
) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/reminders", {
      params: { path: { company_id: companyId }, query },
    }),
  );
}

/** Politique effective de relance automatique du dossier (Phase B, lot 2) :
 * défauts d'affichage si jamais paramétrée (relances automatiques désactivées). */
export async function getSalesReminderPolicy(companyId: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/reminders/policy", {
      params: { path: { company_id: companyId } },
    }),
  );
}

/** Assistant de migration : profils de correspondance et traces des migrations. */
export async function getImportProfiles(companyId: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/accounting-import-assistant/profiles", {
      params: { path: { company_id: companyId } },
    }),
  );
}

export async function getImportMappingRuns(companyId: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/accounting-import-assistant/runs", {
      params: { path: { company_id: companyId } },
    }),
  );
}

/** Déclenchements automatiques de l'assistant IA du dossier (7F). */
export async function getAiAutomation(companyId: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/ai/automation", {
      params: { path: { company_id: companyId } },
    }),
  );
}

/** Messages de relance préparés par l'IA, à relire avant de relancer (7F2). */
export async function getAiReminderDrafts(companyId: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/ai/reminder-drafts", {
      params: { path: { company_id: companyId } },
    }),
  );
}

/** Exports préparés en tâche de fond par la personne connectée (L16b), récents d'abord. */
export async function getExportJobs(companyId: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/export-jobs", {
      params: { path: { company_id: companyId }, query: { limit: 50 } },
    }),
  );
}

/** Dernières questions IA de la personne connectée dans le dossier (7D). */
/** Agents IA (A03c) : propositions en attente de décision et dernières exécutions. */
export async function getAgentProposals(
  companyId: string,
  status: "PENDING" | "REJECTED" | undefined = "PENDING",
  limit = 50,
) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/ai/agent-proposals", {
      params: { path: { company_id: companyId }, query: { status, limit } },
    }),
  );
}

export async function getAgentStates(companyId: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/ai/agents", {
      params: { path: { company_id: companyId } },
    }),
  );
}

export async function getAgentsStatus(companyId: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/ai/agents/status", {
      params: { path: { company_id: companyId } },
    }),
  );
}

export async function getAgentRuns(companyId: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/ai/agent-runs", {
      params: { path: { company_id: companyId }, query: { limit: 50 } },
    }),
  );
}

/** Phrases analysées pour la saisie guidée (7G) : historique de la personne connectée. */
export async function getAiGuidedDrafts(companyId: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/ai/guided-drafts", {
      params: { path: { company_id: companyId } },
    }),
  );
}

export async function getAiSalesDrafts(companyId: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/ai/sales-drafts", {
      params: { path: { company_id: companyId } },
    }),
  );
}

/** Proposition 7H de la personne connectée, ou null (introuvable, autre personne). */
export async function getAiSalesDraft(companyId: string, draftId: string) {
  const result = await (await api()).GET("/api/v1/companies/{company_id}/ai/sales-drafts/{draft_id}", {
    params: { path: { company_id: companyId, draft_id: draftId } },
  });
  if (result.response.status === 404) return null;
  return read(Promise.resolve(result));
}

/** Textes collés pour une fiche tiers (7I) : historique de la personne connectée. */
export async function getAiPartnerDrafts(companyId: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/ai/partner-drafts", {
      params: { path: { company_id: companyId } },
    }),
  );
}

/** Proposition 7I de la personne connectée, ou null (introuvable, autre personne). */
export async function getAiPartnerDraft(companyId: string, draftId: string) {
  const result = await (await api()).GET("/api/v1/companies/{company_id}/ai/partner-drafts/{draft_id}", {
    params: { path: { company_id: companyId, draft_id: draftId } },
  });
  if (result.response.status === 404) return null;
  return read(Promise.resolve(result));
}

export async function getAiDocQuestions(companyId: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/ai/doc-questions", {
      params: { path: { company_id: companyId } },
    }),
  );
}

export async function getAiQuestions(companyId: string) {
  return read(
    (await api()).GET("/api/v1/companies/{company_id}/ai/questions", {
      params: { path: { company_id: companyId } },
    }),
  );
}
