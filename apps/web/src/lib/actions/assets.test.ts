import { afterEach, describe, expect, it, vi } from "vitest";

import { form, IDLE, nextHeadersMock, stubApi } from "@/test/server-actions";

vi.mock("next/headers", () => nextHeadersMock());
vi.mock("next/cache", () => ({ refresh: vi.fn(), revalidatePath: vi.fn() }));

const assets = await import("./assets");
const base = "/api/v1/companies/c1/fixed-assets";
const ASSET = { code: "IMMO-01", label: "Camion", acquired_on: "2026-03-01", cost: "120 000 000", residual: "0", periods: "60" };

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("registre des immobilisations (V09c)", () => {
  it.each([
    [{ ...ASSET, code: "" }],
    [{ ...ASSET, acquired_on: "01/03/2026" }],
    [{ ...ASSET, cost: "0" }],
    [{ ...ASSET, residual: "abc" }],
    [{ ...ASSET, periods: "0" }],
    [{ ...ASSET, periods: "1201" }],
  ])("saisie incomplète refusée sans appel (%#)", async (values) => {
    const sent = stubApi();
    expect(await assets.createAssetAction("c1", 0, false, IDLE, form(values))).toEqual({
      status: "error",
      message: "Renseignez la référence, la désignation, la date, un coût positif et une durée entre 1 et 1200.",
    });
    expect(sent).toEqual([]);
  });

  it("valeur résiduelle supérieure au coût refusée (comparaison sans flottant)", async () => {
    const sent = stubApi();
    expect(await assets.createAssetAction("c1", 0, true, IDLE, form({ ...ASSET, cost: "900", residual: "1000" }))).toEqual({
      status: "error",
      message: "Residual value cannot exceed cost.",
    });
    expect(sent).toEqual([]);
  });

  it("inscription transmise, aucune écriture", async () => {
    const sent = stubApi(() => ({ status: 201, body: {} }));
    expect(await assets.createAssetAction("c1", 0, false, IDLE, form(ASSET))).toEqual({ status: "success", message: "Immobilisation enregistrée." });
    expect(sent[0]).toEqual({
      method: "POST",
      path: base,
      body: { code: "IMMO-01", label: "Camion", acquired_on: "2026-03-01", cost: "120000000", residual: "0", periods: 60 },
    });
  });
});

describe("cession (P18)", () => {
  const DISPOSAL = { disposed_on: "2027-01-15", proceeds: "40 000 000", completed_periods: "10", kind: "current" };

  it.each([
    [{ ...DISPOSAL, disposed_on: "" }],
    [{ ...DISPOSAL, completed_periods: "61" }],
    [{ ...DISPOSAL, kind: "vente" }],
    [{ ...DISPOSAL, proceeds: "x" }],
  ])("saisie invalide refusée sans appel (%#)", async (values) => {
    const sent = stubApi();
    expect(await assets.disposalProposalAction("c1", "a1", 0, false, 60, IDLE, form(values))).toEqual({
      status: "error",
      message: "Renseignez la date de cession, le produit et le nombre de périodes écoulées.",
    });
    expect(sent).toEqual([]);
  });

  it("aperçu par défaut, sans message", async () => {
    const proposal = { gain: "1000" };
    const sent = stubApi(() => ({ status: 200, body: proposal }));
    expect(await assets.disposalProposalAction("c1", "a1", 0, false, 60, IDLE, form({ ...DISPOSAL, kind: "hao" }))).toEqual({
      status: "success",
      data: { proposal },
    });
    expect(sent[0]).toEqual({
      method: "POST",
      path: `${base}/a1/disposal-preview`,
      body: { disposed_on: "2027-01-15", proceeds: "40000000", completed_periods: 10, kind: "hao" },
    });
  });

  it("enregistrement : proposition auditée, note transmise", async () => {
    const proposal = { id: "p1" };
    const sent = stubApi(() => ({ status: 201, body: proposal }));
    const values = form({ ...DISPOSAL, intent: "record", note: "Vente au garage" });
    expect(await assets.disposalProposalAction("c1", "a1", 0, true, 60, IDLE, values)).toEqual({
      status: "success",
      message: "Disposal proposal recorded in the audit trail (no journal entry posted).",
      data: { proposal },
    });
    expect(sent[0]?.path).toBe(`${base}/a1/disposal-proposals`);
    expect(sent[0]?.body).toMatchObject({ note: "Vente au garage", kind: "current" });
  });

  it("refus de l'API à l'aperçu comme à l'enregistrement", async () => {
    stubApi(() => ({ status: 422, body: { detail: "Cession impossible.", code: "invalid" } }));
    expect(await assets.disposalProposalAction("c1", "a1", 0, false, 60, IDLE, form(DISPOSAL))).toMatchObject({ status: "error", message: "Cession impossible." });
    expect(await assets.disposalProposalAction("c1", "a1", 0, false, 60, IDLE, form({ ...DISPOSAL, intent: "record" }))).toMatchObject({ status: "error" });
  });
});
