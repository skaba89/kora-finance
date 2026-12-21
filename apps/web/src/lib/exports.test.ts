import { describe, expect, it } from "vitest";

import { agingExportHref, axisExportHref, depreciationExportHref, exportHref, exportPath, exportQuery, isExportKind, payrollJournalExportHref, payslipExportHref, previsionsExportHref } from "./exports";

const FY = "0b7c4c4e-8a6e-4f0e-9a51-3f6f1f2d9c11";

describe("exports", () => {
  it("construit puis relit un lien de téléchargement", () => {
    const href = exportHref("c1", "balance", "pdf", { fiscalYearId: FY, dateFrom: "2026-03-01" });
    expect(href).toBe(`/dossiers/c1/exports/balance?format=pdf&exercice=${FY}&du=2026-03-01`);
    const params = new URL(href, "https://kora.test").searchParams;
    expect(exportQuery("balance", params)).toEqual({ format: "pdf", fiscal_year_id: FY, date_from: "2026-03-01" });
  });

  it("refuse format, exercice ou type inconnus et ignore les paramètres invalides", () => {
    expect(exportQuery("balance", new URLSearchParams({ format: "csv", exercice: FY }))).toBeNull();
    expect(exportQuery("balance", new URLSearchParams({ format: "pdf", exercice: "x" }))).toBeNull();
    expect(
      exportQuery("balance", new URLSearchParams({ format: "xlsx", exercice: FY, du: "01/03/2026", compte_id: "1" })),
    ).toEqual({ format: "xlsx", fiscal_year_id: FY });
    expect(isExportKind("balance")).toBe(true);
    expect(isExportKind("toString")).toBe(false);
  });
});

describe("exports prévisions de trésorerie (Phase 3E)", () => {
  it("construit puis relit un lien prévisions", () => {
    const href = previsionsExportHref("c1", "xlsx", 60, "PRUDENT");
    expect(href).toBe("/dossiers/c1/exports/previsions-tresorerie?format=xlsx&horizon=60&scenario=PRUDENT");
    const params = new URL(href, "https://kora.test").searchParams;
    expect(exportQuery("previsions-tresorerie", params)).toEqual({
      format: "xlsx",
      horizon: 60,
      scenario: "PRUDENT",
    });
    expect(isExportKind("previsions-tresorerie")).toBe(true);
  });

  it("refuse horizon, scénario ou format hors liste blanche", () => {
    const base = { format: "pdf", horizon: "90", scenario: "NEUTRE" } as Record<string, string>;
    expect(exportQuery("previsions-tresorerie", new URLSearchParams({ ...base, horizon: "45" }))).toBeNull();
    expect(exportQuery("previsions-tresorerie", new URLSearchParams({ ...base, scenario: "MAGIQUE" }))).toBeNull();
    expect(exportQuery("previsions-tresorerie", new URLSearchParams({ ...base, format: "csv" }))).toBeNull();
    // Les paramètres d'exercice ne s'appliquent pas à la prévision : ignorés, non reconnus.
    expect(exportQuery("previsions-tresorerie", new URLSearchParams({ format: "pdf", exercice: FY }))).toBeNull();
  });
});

describe("exports balance âgée clients (lot B-4)", () => {
  it("construit puis relit un lien balance âgée (situation du jour ou datée)", () => {
    const href = agingExportHref("c1", "pdf");
    expect(href).toBe("/dossiers/c1/exports/balance-agee?format=pdf");
    let params = new URL(href, "https://kora.test").searchParams;
    expect(exportQuery("balance-agee", params)).toEqual({ format: "pdf" });
    params = new URL(agingExportHref("c1", "xlsx", "2026-03-01"), "https://kora.test").searchParams;
    expect(exportQuery("balance-agee", params)).toEqual({ format: "xlsx", as_of: "2026-03-01" });
    expect(isExportKind("balance-agee")).toBe(true);
  });

  it("refuse un format hors liste et ignore les paramètres d'exercice", () => {
    expect(
      exportQuery("balance-agee", new URLSearchParams({ format: "csv" })),
    ).toBeNull();
    expect(
      exportQuery("balance-agee", new URLSearchParams({ format: "pdf", exercice: FY })),
    ).toEqual({ format: "pdf" });
    // Date invalide : ignorée, la situation reste « au jour présent ».
    expect(
      exportQuery("balance-agee", new URLSearchParams({ format: "pdf", au_jour: "01/03/2026" })),
    ).toEqual({ format: "pdf" });
  });
});

describe("export du suivi budgétaire (V07c)", () => {
  it("transmet uniquement le format et l'exercice", () => {
    const href = exportHref("c1", "budget", "xlsx", { fiscalYearId: FY, dateFrom: "2026-03-01", accountId: FY });
    const params = new URL(href, "https://kora.test").searchParams;
    expect(exportQuery("budget", params)).toEqual({ format: "xlsx", fiscal_year_id: FY });
    expect(isExportKind("budget")).toBe(true);
  });

  it("refuse un exercice ou un format invalide", () => {
    expect(exportQuery("budget", new URLSearchParams({ format: "pdf", exercice: "x" }))).toBeNull();
    expect(exportQuery("budget", new URLSearchParams({ format: "csv", exercice: FY }))).toBeNull();
  });
});

describe("export de l'échéancier d'amortissement (V09c)", () => {
  it("transmet l'immobilisation en chemin et le seul format en requête", () => {
    const href = depreciationExportHref("c1", "pdf", FY);
    const params = new URL(href, "https://kora.test").searchParams;
    expect(exportQuery("amortissements", params)).toEqual({ format: "pdf" });
    expect(exportPath("amortissements", "c1", params)).toEqual({ company_id: "c1", asset_id: FY });
    expect(exportPath("balance", "c1", params)).toEqual({ company_id: "c1" });
  });

  it("refuse une immobilisation invalide", () => {
    expect(exportQuery("amortissements", new URLSearchParams({ format: "pdf", immobilisation: "../x" }))).toBeNull();
  });
});

describe("export analytique (V08c)", () => {
  const FY = "11111111-1111-4111-8111-111111111111";
  it("exercice entier, sans période ni compte transmis", () => {
    const params = new URLSearchParams({ format: "pdf", exercice: FY, du: "2026-03-01", compte_id: FY });
    expect(isExportKind("analytique")).toBe(true);
    expect(exportQuery("analytique", params)).toEqual({ format: "pdf", fiscal_year_id: FY });
    expect(exportQuery("analytique", new URLSearchParams({ format: "pdf" }))).toBeNull();
  });
});

describe("export de la marge par axe (P07-C)", () => {
  const href = (valueIds: string[]) =>
    axisExportHref("c1", "xlsx", { fiscalYearId: FY, axisId: FY, dateFrom: "2026-01-01", dateTo: "2026-03-31", valueIds });

  it("transmet un seul axe, la période et les valeurs filtrées", () => {
    const params = new URL(href([FY]), "https://kora.test").searchParams;
    expect(isExportKind("analytique-axe")).toBe(true);
    expect(exportQuery("analytique-axe", params)).toEqual({
      format: "xlsx", fiscal_year_id: FY, axis_id: FY, date_from: "2026-01-01", date_to: "2026-03-31", value_id: [FY],
    });
    expect(exportQuery("analytique-axe", new URL(href([]), "https://kora.test").searchParams)).not.toHaveProperty("value_id");
  });

  it("refuse un axe absent ou une valeur illisible, sans élargir le filtre", () => {
    expect(exportQuery("analytique-axe", new URLSearchParams({ format: "pdf", exercice: FY }))).toBeNull();
    expect(exportQuery("analytique-axe", new URL(href([FY, "x"]), "https://kora.test").searchParams)).toBeNull();
  });
});

describe("documents de paie simulée (P17)", () => {
  const ID = "22222222-2222-4222-8222-222222222222";
  it("bulletin : PDF seulement, identifiant en chemin", () => {
    const params = new URL(payslipExportHref("c1", ID), "https://kora.test").searchParams;
    expect(exportQuery("bulletin-paie", params)).toEqual({ format: "pdf" });
    expect(exportPath("bulletin-paie", "c1", params)).toEqual({ company_id: "c1", slip_id: ID });
    expect(exportQuery("bulletin-paie", new URLSearchParams({ format: "xlsx", bulletin: ID }))).toBeNull();
    expect(exportQuery("bulletin-paie", new URLSearchParams({ format: "pdf", bulletin: "../x" }))).toBeNull();
  });
  it("journal : PDF ou Excel d'un lot", () => {
    const params = new URL(payrollJournalExportHref("c1", "xlsx", ID), "https://kora.test").searchParams;
    expect(exportQuery("journal-paie", params)).toEqual({ format: "xlsx" });
    expect(exportPath("journal-paie", "c1", params)).toEqual({ company_id: "c1", run_id: ID });
    expect(exportQuery("journal-paie", new URLSearchParams({ format: "pdf" }))).toBeNull();
  });
});
