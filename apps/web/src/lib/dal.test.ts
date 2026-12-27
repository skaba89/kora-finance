import { afterEach, describe, expect, it, vi } from "vitest";

import { nextHeadersMock, stubApi } from "@/test/server-actions";

import type { Company } from "./dal";

vi.mock("server-only", () => ({}));
vi.mock("next/headers", () => nextHeadersMock());
vi.mock("next/navigation", () => ({
  redirect: (url: string) => {
    throw new Error(`redirection:${url}`);
  },
  notFound: () => {
    throw new Error("introuvable");
  },
}));

const dal = await import("./dal");
const C = "c1";
const base = `/api/v1/companies/${C}`;

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("lecture : issue selon la réponse de l'API", () => {
  it("données renvoyées telles quelles", async () => {
    stubApi(() => ({ status: 200, body: { items: [{ id: "j1" }] } }));
    expect(await dal.getJournals(C)).toEqual({ items: [{ id: "j1" }] });
  });

  it("session expirée (401) : redirection vers la connexion", async () => {
    stubApi(() => ({ status: 401, body: { detail: "Session expirée.", code: "unauthorized" } }));
    await expect(dal.getFiscalYears(C)).rejects.toThrow("redirection:/connexion");
  });

  it("dossier inaccessible (404) : page introuvable, sans révéler son existence", async () => {
    stubApi(() => ({ status: 404, body: { detail: "Introuvable.", code: "not_found" } }));
    await expect(dal.getMembers(C)).rejects.toThrow("introuvable");
  });

  it("autre échec : erreur explicite avec le statut et le message de l'API, jamais de page vide", async () => {
    stubApi(() => ({ status: 503, body: { detail: "Base indisponible.", code: "unavailable" } }));
    await expect(dal.getDashboard(C)).rejects.toThrow("API 503 : Base indisponible.");
    stubApi(() => ({ status: 500 }));
    await expect(dal.getTaxRates(C)).rejects.toThrow("API 500 : erreur inattendue");
  });
});

describe("comptes actifs du sélecteur de saisie : toutes les pages", () => {
  it("pages de 200 enchaînées jusqu'au total", async () => {
    const page = (offset: number, count: number) =>
      Array.from({ length: count }, (_, index) => ({ id: `a${offset + index}` }));
    const sent = stubApi((request) => {
      const offset = Number(new URL(request.path, "http://x").searchParams.get("offset"));
      return { status: 200, body: { items: page(offset, offset < 400 ? 200 : 50), total: 450 } };
    });
    const accounts = await dal.getActiveAccounts(C);
    expect(accounts).toHaveLength(450);
    expect(accounts.at(-1)).toEqual({ id: "a449" });
    expect(sent.map((request) => request.path)).toEqual([
      `${base}/accounts?active_only=true&limit=200&offset=0`,
      `${base}/accounts?active_only=true&limit=200&offset=200`,
      `${base}/accounts?active_only=true&limit=200&offset=400`,
    ]);
  });

  it("page vide avant le total annoncé : arrêt, pas de boucle infinie", async () => {
    let calls = 0;
    stubApi(() => {
      calls += 1;
      return { status: 200, body: { items: calls === 1 ? [{ id: "a0" }] : [], total: 999 } };
    });
    expect(await dal.getActiveAccounts(C)).toEqual([{ id: "a0" }]);
    expect(calls).toBe(2);
  });
});

describe("droits affichés à l'écran", () => {
  const company = (archived: boolean, permissions: string[]) =>
    ({ company: { archived_at: archived ? "2026-12-01T00:00:00Z" : null }, permissions }) as unknown as Company;

  it("dossier actif : permission accordée seulement si l'API la donne", () => {
    const active = company(false, ["entries:read", "entries:write"]);
    expect(dal.can(active, "entries:write")).toBe(true);
    expect(dal.can(active, "entries:read")).toBe(true);
    expect(dal.can(active, "treasury:manage")).toBe(false);
  });

  it("dossier archivé : lecture seule, même avec la permission d'écriture", () => {
    const archived = company(true, ["entries:read", "entries:write", "company:update"]);
    expect(dal.can(archived, "entries:write")).toBe(false);
    expect(dal.can(archived, "entries:read")).toBe(true);
    expect(dal.can(archived, "treasury:read")).toBe(false);
    // L'administration (archivage, consommation, retrait d'accès) reste possible.
    expect(dal.administers(archived)).toBe(true);
    expect(dal.administers(company(false, ["entries:write"]))).toBe(false);
  });
});

describe("lectures : route et paramètres transmis à l'API", () => {
  it.each<[string, () => Promise<unknown>, string]>([
    ["utilisateur", () => dal.getCurrentUser(), "/api/v1/auth/me"],
    ["dossiers", () => dal.getCompanies(), "/api/v1/companies"],
    ["cabinets", () => dal.getFirms(), "/api/v1/firms"],
    ["portefeuille du cabinet", () => dal.getFirmPortfolio("f1"), "/api/v1/firms/f1/portfolio"],
    ["membres du cabinet", () => dal.getFirmMembers("f1"), "/api/v1/firms/f1/members"],
    ["affectations du cabinet", () => dal.getFirmAssignments("f1"), "/api/v1/firms/f1/assignments"],
    ["consommation du cabinet", () => dal.getFirmUsage("f1"), "/api/v1/firms/f1/commercial-usage"],
    ["dossier", () => dal.getCompany(C), base],
    ["modules", () => dal.getModuleCapabilities(C), `${base}/module-capabilities`],
    [
      "plan comptable filtré",
      () => dal.getAccounts(C, { q: "banque", class: 5, active_only: true, limit: 50, offset: 100 }),
      `${base}/accounts?q=banque&class=5&active_only=true&limit=50&offset=100`,
    ],
    ["invitations", () => dal.getInvitations(C), `${base}/invitations`],
    [
      "tiers",
      () => dal.getPartners(C, { kind: "CLIENT", active: true, limit: 20, offset: 0 }),
      `${base}/partners?kind=CLIENT&active=true&limit=20&offset=0`,
    ],
    ["tiers (fiche)", () => dal.getPartner(C, "p1"), `${base}/partners/p1`],
    [
      "documents de vente",
      () => dal.getSalesDocuments(C, { kind: "invoice", status: "ISSUED", limit: 20, offset: 40 }),
      `${base}/sales?kind=invoice&status=ISSUED&limit=20&offset=40`,
    ],
    ["comptes financiers", () => dal.getTreasuryAccounts(C), `${base}/treasury/accounts`],
    [
      "candidats de rapprochement",
      () => dal.getMatchCandidates(C, "r1", "l1"),
      `${base}/treasury/statements/r1/lines/l1/candidates`,
    ],
    ["vue du rapprochement", () => dal.getReconciliationOverview(C, "b1"), `${base}/treasury/accounts/b1/reconciliation`],
    [
      "écritures",
      () => dal.getEntries(C, { status: "DRAFT", q: "loyer", limit: 25, offset: 0 }),
      `${base}/entries?status=DRAFT&q=loyer&limit=25&offset=0`,
    ],
    ["écriture", () => dal.getEntry(C, "e1"), `${base}/entries/e1`],
    ["saisie guidée", () => dal.getGuidedOptions(C), `${base}/guided-entries/options`],
    ["pièces", () => dal.getAttachments(C, "e1"), `${base}/entries/e1/attachments`],
    [
      "balance",
      () => dal.getTrialBalance(C, { fiscal_year_id: "y1", class: 4, include_zero: false }),
      `${base}/trial-balance?fiscal_year_id=y1&class=4&include_zero=false`,
    ],
    ["revue", () => dal.getCompanyReview(C, { fiscal_year_id: "y1" }), `${base}/review?fiscal_year_id=y1`],
    ["intégrité", () => dal.getCompanyIntegrity(C, "y1"), `${base}/integrity?fiscal_year_id=y1`],
    ["passages d'intégrité", () => dal.getIntegrityRuns(C, "y1"), `${base}/integrity/runs?fiscal_year_id=y1`],
    [
      "commentaire de revue",
      () => dal.getReviewCommentary(C, { fiscal_year_id: "y1", date_to: "2027-06-30" }),
      `${base}/ai/review-commentaries/latest?fiscal_year_id=y1&date_to=2027-06-30`,
    ],
    [
      "grand livre",
      () => dal.getLedger(C, { fiscal_year_id: "y1", account_id: "a1", limit: 100, offset: 0 }),
      `${base}/ledger?fiscal_year_id=y1&account_id=a1&limit=100&offset=0`,
    ],
    [
      "lignes lettrables",
      () => dal.getLetterableLines(C, { account_id: "a1", status: "open", limit: 50, offset: 0 }),
      `${base}/lettering/lines?account_id=a1&status=open&limit=50&offset=0`,
    ],
    ["contrôle de clôture", () => dal.getClosingCheck(C, "y1"), `${base}/fiscal-years/y1/closing-check`],
    [
      "états financiers",
      () => dal.getFinancialStatements(C, { fiscal_year_id: "y1" }),
      `${base}/financial-statements?fiscal_year_id=y1`,
    ],
    ["TFT", () => dal.getCashFlowStatement(C, { fiscal_year_id: "y1" }), `${base}/cash-flow-statement?fiscal_year_id=y1`],
    ["journal d'audit", () => dal.getAuditEvents(C, 50, 100), `${base}/audit-events?limit=50&offset=100`],
    [
      "prévision de trésorerie",
      () => dal.getCashflowForecast(C, { horizon: 90, scenario: "PRUDENT" }),
      `${base}/cashflow/forecast?horizon=90&scenario=PRUDENT`,
    ],
    ["réglages de prévision", () => dal.getCashflowSettings(C), `${base}/cashflow/settings`],
    ["instantanés (10 par défaut)", () => dal.getCashflowSnapshots(C), `${base}/cashflow/snapshots?limit=10`],
    ["instantané", () => dal.getCashflowSnapshot(C, "s1"), `${base}/cashflow/snapshots/s1`],
    ["prévu / réalisé", () => dal.getCashflowVsActual(C, "s1"), `${base}/cashflow/snapshots/s1/vs-actual`],
    ["consommation du dossier", () => dal.getCompanyUsage(C), `${base}/commercial-usage`],
    [
      "documents d'achat",
      () => dal.getPurchaseDocuments(C, { kind: "supplier_invoice", limit: 20, offset: 0 }),
      `${base}/purchases?kind=supplier_invoice&limit=20&offset=0`,
    ],
    [
      "bons de commande",
      () => dal.getPurchaseOrders(C, { status: "SUBMITTED", limit: 20, offset: 0 }),
      `${base}/purchase-orders?status=SUBMITTED&limit=20&offset=0`,
    ],
    ["engagements (tous exercices)", () => dal.getPurchaseBudgetCommitments(C), `${base}/purchase-budget-commitments`],
    [
      "engagements d'un exercice",
      () => dal.getPurchaseBudgetCommitments(C, "y1"),
      `${base}/purchase-budget-commitments?fiscal_year_id=y1`,
    ],
    ["règles d'approbation", () => dal.getPurchaseApprovalRules(C), `${base}/purchase-approval-rules`],
    ["bon de commande", () => dal.getPurchaseOrder(C, "bc1"), `${base}/purchase-orders/bc1`],
    [
      "décaissements",
      () => dal.getPurchasePayments(C, { partner_id: "p1", limit: 20, offset: 0 }),
      `${base}/purchase-payments?partner_id=p1&limit=20&offset=0`,
    ],
    ["balance âgée fournisseurs", () => dal.getPayablesAging(C), `${base}/payables/aging`],
    ["balance âgée fournisseurs datée", () => dal.getPayablesAging(C, "2027-03-31"), `${base}/payables/aging?as_of=2027-03-31`],
    [
      "encaissements",
      () => dal.getSalesPayments(C, { document_id: "d1", limit: 20, offset: 0 }),
      `${base}/payments?document_id=d1&limit=20&offset=0`,
    ],
    ["balance âgée clients", () => dal.getSalesAging(C, "2027-03-31"), `${base}/receivables/aging?as_of=2027-03-31`],
    ["échéanciers clients", () => dal.getSalesSchedules(C), `${base}/receivables/schedules`],
    ["indicateurs de recouvrement", () => dal.getSalesKpis(C), `${base}/receivables/kpis`],
    [
      "indicateurs de recouvrement datés",
      () => dal.getSalesKpis(C, "2027-03-31", 90),
      `${base}/receivables/kpis?as_of=2027-03-31&lookback_days=90`,
    ],
    ["factures échues", () => dal.getSalesOverdue(C, "2027-03-31"), `${base}/receivables/overdue?as_of=2027-03-31`],
    ["relances", () => dal.getSalesReminders(C, { document_id: "d1" }), `${base}/reminders?document_id=d1`],
    ["politique de relance", () => dal.getSalesReminderPolicy(C), `${base}/reminders/policy`],
    ["profils d'import", () => dal.getImportProfiles(C), `${base}/accounting-import-assistant/profiles`],
    ["migrations", () => dal.getImportMappingRuns(C), `${base}/accounting-import-assistant/runs`],
    ["automatisations IA", () => dal.getAiAutomation(C), `${base}/ai/automation`],
    ["relances préparées par l'IA", () => dal.getAiReminderDrafts(C), `${base}/ai/reminder-drafts`],
    ["exports", () => dal.getExportJobs(C), `${base}/export-jobs?limit=50`],
    ["propositions en attente", () => dal.getAgentProposals(C), `${base}/ai/agent-proposals?status=PENDING&limit=50`],
    [
      "propositions rejetées",
      () => dal.getAgentProposals(C, "REJECTED", 20),
      `${base}/ai/agent-proposals?status=REJECTED&limit=20`,
    ],
    ["agents du dossier", () => dal.getAgentStates(C), `${base}/ai/agents`],
    ["état des agents", () => dal.getAgentsStatus(C), `${base}/ai/agents/status`],
    ["exécutions des agents", () => dal.getAgentRuns(C), `${base}/ai/agent-runs?limit=50`],
    ["questions IA", () => dal.getAiQuestions(C), `${base}/ai/questions`],
  ])("%s", async (_, call, path) => {
    const sent = stubApi(() => ({ status: 200, body: { ok: true } }));
    expect(await call()).toEqual({ ok: true });
    expect(sent).toEqual([{ method: "GET", path, body: undefined }]);
  });
});

describe("moteur IA annoncé", () => {
  it("lit le seul nom du moteur, sans dossier", async () => {
    const sent = stubApi(() => ({ status: 200, body: { engine: "dsig" } }));
    expect(await dal.getAiEngine()).toBe("dsig");
    expect(sent).toEqual([{ method: "GET", path: "/api/v1/ai/engine", body: undefined }]);
  });
});
