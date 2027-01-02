import { afterEach, describe, expect, it, vi } from "vitest";

import { form, IDLE, nextHeadersMock, stubApi } from "@/test/server-actions";

vi.mock("next/headers", () => nextHeadersMock());
vi.mock("next/cache", () => ({ refresh: vi.fn(), revalidatePath: vi.fn() }));

const budgets = await import("./budgets");
const C = "c1";
const base = `/api/v1/companies/${C}/budgets`;

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("budgets (V07)", () => {
  it("création : compte et montant exigés, sans appel sinon", async () => {
    const sent = stubApi();
    expect(await budgets.createBudgetAction(C, "fy", 0, false, IDLE, form({ amount: "1000" }))).toEqual({
      status: "error",
      message: "Sélectionnez un compte et saisissez un montant valide.",
    });
    expect(await budgets.createBudgetAction(C, "fy", 0, true, IDLE, form({ account_id: "a", amount: "12,5" }))).toEqual({
      status: "error",
      message: "Select an account and enter a valid amount.",
    });
    expect(sent).toEqual([]);
  });

  it("création transmise en chaîne de chiffres, exercice et compte compris", async () => {
    const sent = stubApi(() => ({ status: 201, body: {} }));
    const state = await budgets.createBudgetAction(C, "fy", 0, false, IDLE, form({ account_id: "a1", amount: "1 500 000" }));
    expect(state).toEqual({ status: "success", message: "Budget créé." });
    expect(sent).toEqual([{ method: "POST", path: base, body: { fiscal_year_id: "fy", account_id: "a1", amount: "1500000" } }]);
  });

  it("refus de l'API : message de l'API rendu tel quel", async () => {
    stubApi(() => ({ status: 409, body: { detail: "Budget déjà défini.", code: "budget_exists" } }));
    expect(await budgets.createBudgetAction(C, "fy", 0, false, IDLE, form({ account_id: "a1", amount: "10" }))).toMatchObject({
      status: "error",
      message: "Budget déjà défini.",
    });
  });

  it.each([
    [{ amount: "10", reason: "ok" }],
    [{ amount: "abc", reason: "révision annuelle" }],
    [{ amount: "10", reason: "x".repeat(501) }],
  ])("révision refusée sans appel (%j)", async (values) => {
    const sent = stubApi();
    expect(await budgets.reviseBudgetAction(C, "b1", 3, 0, false, IDLE, form(values))).toEqual({
      status: "error",
      message: "Saisissez un montant valide et un motif (3 à 500 caractères).",
    });
    expect(sent).toEqual([]);
  });

  it("révision : motif et révision attendue transmis", async () => {
    const sent = stubApi(() => ({ status: 201, body: {} }));
    expect(await budgets.reviseBudgetAction(C, "b1", 3, 0, true, IDLE, form({ amount: "2000", reason: "Nouvel appel d'offres" }))).toEqual({
      status: "success",
      message: "Budget revised.",
    });
    expect(sent[0]).toEqual({
      method: "POST",
      path: `${base}/b1/revisions`,
      body: { amount: "2000", reason: "Nouvel appel d'offres", expected_revision: 3 },
    });
  });

  it("profil mensuel : un poids par mois, au moins un non nul", async () => {
    const sent = stubApi(() => ({ status: 201, body: {} }));
    expect(await budgets.phaseBudgetAction(C, "b1", 1, 3, false, IDLE, form({ poids_0: "0", poids_1: "0", poids_2: "0" }))).toEqual({
      status: "error",
      message: "Saisissez un poids entier par mois (0 à 1 000 000), au moins un non nul.",
    });
    expect(sent).toEqual([]);
    expect(await budgets.phaseBudgetAction(C, "b1", 1, 3, false, IDLE, form({ poids_0: "1", poids_1: "2", poids_2: "1" }))).toEqual({
      status: "success",
      message: "Profil mensuel enregistré.",
    });
    expect(sent[0]).toEqual({ method: "POST", path: `${base}/b1/phasings`, body: { weights: [1, 2, 1], expected_version: 1 } });
  });
});
