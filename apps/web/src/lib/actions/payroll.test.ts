import { afterEach, describe, expect, it, vi } from "vitest";

import { form, IDLE, nextHeadersMock, stubApi } from "@/test/server-actions";

vi.mock("next/headers", () => nextHeadersMock());
vi.mock("next/cache", () => ({ refresh: vi.fn(), revalidatePath: vi.fn() }));
vi.mock("next/navigation", () => ({
  redirect: (url: string) => {
    throw new Error(`redirection:${url}`);
  },
}));

const payroll = await import("./payroll");
const C = "c1";
const base = `/api/v1/companies/${C}/payroll`;

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

const employee = { matricule: "M001", full_name: "Aïssata Camara", hired_on: "2026-01-02" };

describe("salariés et contrats (paie en simulation, P17)", () => {
  it.each([
    [{ ...employee, matricule: "" }],
    [{ ...employee, hired_on: "02/01/2026" }],
    [{ ...employee, left_on: "bientôt" }],
  ])("fiche incomplète refusée sans appel (%j)", async (values) => {
    const sent = stubApi();
    expect(await payroll.createEmployeeAction(C, false, IDLE, form(values))).toEqual({
      status: "error",
      message: "Renseignez le matricule, le nom et la date d'entrée.",
    });
    expect(await payroll.updateEmployeeAction(C, "s1", true, IDLE, form(values))).toEqual({
      status: "error",
      message: "Fill in the name and valid dates.",
    });
    expect(sent).toEqual([]);
  });

  it("création : champs facultatifs vides à null, redirection vers la fiche", async () => {
    const sent = stubApi(() => ({ status: 201, body: { id: "s9" } }));
    await expect(payroll.createEmployeeAction(C, false, IDLE, form({ ...employee, job_title: "Comptable" }))).rejects.toThrow(
      `redirection:/dossiers/${C}/paie/salaries/s9`,
    );
    expect(sent[0]).toEqual({
      method: "POST",
      path: `${base}/employees`,
      body: {
        ...employee,
        job_title: "Comptable",
        department: null,
        category: null,
        cnss_number: null,
        left_on: null,
      },
    });
  });

  it("mise à jour : message dans la langue de l'écran", async () => {
    const sent = stubApi();
    expect(await payroll.updateEmployeeAction(C, "s1", true, IDLE, form({ ...employee, left_on: "2026-12-31" }))).toEqual({
      status: "success",
      message: "Record updated.",
    });
    expect(sent[0]?.method).toBe("PUT");
    expect((sent[0]?.body as { left_on: string }).left_on).toBe("2026-12-31");
  });

  it.each([
    [{ kind: "FREELANCE", base_salary: "1000000", starts_on: "2026-01-01" }],
    [{ kind: "CDI", base_salary: "0", starts_on: "2026-01-01" }],
    [{ kind: "CDI", base_salary: "1 000 000,50", starts_on: "2026-01-01" }],
    [{ kind: "CDD", base_salary: "1000000", starts_on: "2026-01-01", ends_on: "fin" }],
  ])("contrat invalide refusé sans appel (%j)", async (values) => {
    const sent = stubApi();
    const state = await payroll.createContractAction(C, "s1", false, IDLE, form(values));
    expect(state).toEqual({ status: "error", message: "Renseignez le type, un salaire de base positif et des dates valides." });
    expect(sent).toEqual([]);
  });

  it("contrat et avenant : salaire en chaîne d'unités mineures", async () => {
    const sent = stubApi(() => ({ status: 201, body: {} }));
    await payroll.createContractAction(C, "s1", false, IDLE, form({ kind: "CDI", base_salary: "2 500 000", starts_on: "2026-02-01", amends_current: "1" }));
    expect(sent[0]).toEqual({
      method: "POST",
      path: `${base}/employees/s1/contracts`,
      body: { kind: "CDI", base_salary: "2500000", starts_on: "2026-02-01", ends_on: null, amends_current: true },
    });
  });

  it("fin de contrat : date exigée", async () => {
    const sent = stubApi();
    expect(await payroll.endContractAction(C, "s1", "k1", false, IDLE, form({}))).toEqual({ status: "error", message: "Indiquez une date de fin." });
    expect(await payroll.endContractAction(C, "s1", "k1", false, IDLE, form({ ends_on: "2026-06-30" }))).toEqual({
      status: "success",
      message: "Date de fin enregistrée.",
    });
    expect(sent).toEqual([{ method: "PUT", path: `${base}/employees/s1/contracts/k1/end`, body: { ends_on: "2026-06-30" } }]);
  });
});

describe("lots et bulletins", () => {
  it.each([
    [{ year: "1999", month: "1" }],
    [{ year: "2026", month: "13" }],
    [{ year: "2026", month: "1.5" }],
    [{ year: "", month: "" }],
  ])("période invalide refusée sans appel (%j)", async (values) => {
    const sent = stubApi();
    expect(await payroll.createRunAction(C, false, IDLE, form(values))).toEqual({
      status: "error",
      message: "Choisissez un mois et une année valides.",
    });
    expect(sent).toEqual([]);
  });

  it("création du lot : redirection vers le lot", async () => {
    const sent = stubApi(() => ({ status: 201, body: { id: "l1" } }));
    await expect(payroll.createRunAction(C, false, IDLE, form({ year: "2026", month: "12" }))).rejects.toThrow(
      `redirection:/dossiers/${C}/paie/lots/l1`,
    );
    expect(sent[0]?.body).toEqual({ year: 2026, month: 12 });
  });

  it("recalcul et arrêt : révision attendue transmise ; conflit rendu", async () => {
    const sent = stubApi();
    expect(await payroll.recalculateRunAction(C, "l1", false)).toEqual({ status: "success", message: "Lot recalculé." });
    expect(await payroll.finalizeRunAction(C, "l1", 4, true)).toEqual({
      status: "success",
      message: "Payroll run finalised: it can no longer be changed.",
    });
    expect(sent.map((r) => [r.path, r.body])).toEqual([
      [`${base}/runs/l1/recalculate`, undefined],
      [`${base}/runs/l1/finalize`, { expected_revision: 4 }],
    ]);
    stubApi(() => ({ status: 409, body: { detail: "Le lot a changé." } }));
    expect(await payroll.finalizeRunAction(C, "l1", 4, false)).toEqual({ status: "error", message: "Le lot a changé.", errors: [] });
  });

  it.each([["ok"], ["x".repeat(501)]])("annulation : motif de longueur invalide refusé", async (reason) => {
    const sent = stubApi();
    expect(await payroll.cancelRunAction(C, "l1", 2, false, IDLE, form({ reason }))).toEqual({
      status: "error",
      message: "Indiquez un motif (3 à 500 caractères).",
    });
    expect(sent).toEqual([]);
  });

  it("annulation : motif et révision transmis", async () => {
    const sent = stubApi();
    expect(await payroll.cancelRunAction(C, "l1", 2, false, IDLE, form({ reason: "Erreur de période" }))).toEqual({
      status: "success",
      message: "Lot annulé.",
    });
    expect(sent[0]?.body).toEqual({ expected_revision: 2, reason: "Erreur de période" });
  });

  it("élément variable : nature et montant contrôlés, montant en chaîne", async () => {
    const sent = stubApi();
    expect(await payroll.addItemAction(C, "b1", false, IDLE, form({ kind: "BONUS", amount: "1000" }))).toEqual({
      status: "error",
      message: "Choisissez une nature et un montant positif.",
    });
    expect(await payroll.addItemAction(C, "b1", false, IDLE, form({ kind: "PRIME", amount: "0" }))).toMatchObject({ status: "error" });
    expect(await payroll.addItemAction(C, "b1", false, IDLE, form({ kind: "PRIME", label: "Prime de fin d'année", amount: "150000" }))).toEqual({
      status: "success",
      message: "Élément ajouté, bulletin recalculé.",
    });
    expect(await payroll.removeItemAction(C, "b1", "e1", true)).toEqual({ status: "success", message: "Item removed, payslip recalculated." });
    expect(sent).toEqual([
      { method: "POST", path: `${base}/payslips/b1/items`, body: { kind: "PRIME", label: "Prime de fin d'année", amount: "150000" } },
      { method: "DELETE", path: `${base}/payslips/b1/items/e1`, body: undefined },
    ]);
  });
});
