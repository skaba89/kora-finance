import { afterEach, describe, expect, it, vi } from "vitest";

import { form, IDLE, nextHeadersMock, stubApi } from "@/test/server-actions";

vi.mock("next/headers", () => nextHeadersMock());
vi.mock("next/cache", () => ({ refresh: vi.fn(), revalidatePath: vi.fn() }));

const analytics = await import("./analytics");
const C = "c1";
const base = `/api/v1/companies/${C}/analytics`;
const A = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";
const B = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("catalogue analytique", () => {
  it("centre, axe et valeur : code et libellé exigés, dans la langue de l'écran", async () => {
    const sent = stubApi();
    expect(await analytics.createCenterAction(C, false, IDLE, form({ code: "SIEGE" }))).toEqual({
      status: "error",
      message: "Renseignez le code et le libellé.",
    });
    expect(await analytics.createAxisAction(C, true, IDLE, form({ label: "Projets" }))).toEqual({
      status: "error",
      message: "Fill in the code and the name.",
    });
    expect(await analytics.createAxisValueAction(C, "x1", false, IDLE, form({}))).toMatchObject({ status: "error" });
    expect(sent).toEqual([]);
  });

  it("créations transmises à la bonne route", async () => {
    const sent = stubApi(() => ({ status: 201, body: {} }));
    const values = form({ code: "KDY", label: "Kindia" });
    expect(await analytics.createCenterAction(C, false, IDLE, values)).toEqual({ status: "success", message: "Centre analytique créé." });
    expect(await analytics.createAxisAction(C, true, IDLE, values)).toEqual({ status: "success", message: "Analytic axis created." });
    expect(await analytics.createAxisValueAction(C, "x1", false, IDLE, values)).toEqual({ status: "success", message: "Valeur d'axe créée." });
    expect(sent.map((r) => r.path)).toEqual([`${base}/centers`, `${base}/axes`, `${base}/axes/x1/values`]);
    expect(sent.every((r) => JSON.stringify(r.body) === JSON.stringify({ code: "KDY", label: "Kindia" }))).toBe(true);
  });
});

describe("ventilation par centres (V08c, V08d)", () => {
  it.each([
    [{ [`poids_${A}`]: "1.5" }],
    [{ [`poids_${A}`]: "-1" }],
    [{ [`poids_${A}`]: "1000001" }],
    [{ "poids_pas-un-uuid": "10" }],
  ])("poids invalide refusé sans appel (%j)", async (values) => {
    const sent = stubApi();
    expect(await analytics.allocateLineAction(C, "l1", false, IDLE, form(values))).toEqual({
      status: "error",
      message: "Les poids sont des nombres entiers entre 0 et 1 000 000.",
    });
    expect(sent).toEqual([]);
  });

  it("aucun poids positif : refus", async () => {
    const sent = stubApi();
    expect(await analytics.allocateLineAction(C, "l1", true, IDLE, form({ [`poids_${A}`]: "0", [`poids_${B}`]: " " }))).toEqual({
      status: "error",
      message: "Give a weight to at least one cost centre.",
    });
    expect(sent).toEqual([]);
  });

  it("poids nuls et vides ignorés, autres champs sans effet", async () => {
    const sent = stubApi(() => ({ status: 201, body: {} }));
    const state = await analytics.allocateLineAction(C, "l1", false, IDLE, form({ [`poids_${A}`]: " 3 ", [`poids_${B}`]: "0", note: "x" }));
    expect(state).toEqual({ status: "success", message: "Ligne ventilée." });
    expect(sent[0]).toEqual({ method: "POST", path: `${base}/lines/l1/allocation`, body: { weights: [{ center_id: A, weight: 3 }] } });
  });

  it("correction : motif exigé, version attendue transmise", async () => {
    const sent = stubApi();
    const weights = { [`poids_${A}`]: "1", [`poids_${B}`]: "1" };
    expect(await analytics.correctAllocationAction(C, "l1", 2, false, IDLE, form({ ...weights, reason: "no" }))).toEqual({
      status: "error",
      message: "Indiquez un motif (3 à 500 caractères).",
    });
    expect(sent).toEqual([]);
    expect(await analytics.correctAllocationAction(C, "l1", 2, false, IDLE, form({ ...weights, reason: "Erreur de centre" }))).toEqual({
      status: "success",
      message: "Ventilation corrigée.",
    });
    expect(sent[0]).toEqual({
      method: "POST",
      path: `${base}/lines/l1/allocation/corrections`,
      body: {
        weights: [
          { center_id: A, weight: 1 },
          { center_id: B, weight: 1 },
        ],
        reason: "Erreur de centre",
        expected_version: 2,
      },
    });
  });

  it("conflit de version : erreur de l'API rendue", async () => {
    stubApi(() => ({ status: 409, body: { detail: "Ventilation modifiée entre-temps." } }));
    expect(await analytics.correctAllocationAction(C, "l1", 2, false, IDLE, form({ [`poids_${A}`]: "1", reason: "Erreur" }))).toEqual({
      status: "error",
      message: "Ventilation modifiée entre-temps.",
      errors: [],
    });
  });
});

describe("ventilation multi-axes (P07-C)", () => {
  const target = { companyId: C, axisId: "x1", lineId: "l1", expectedVersion: 0 };

  it("modèle : nom et poids exigés ; message propre aux valeurs d'axe", async () => {
    const sent = stubApi();
    expect(await analytics.createAxisTemplateAction(C, "x1", false, IDLE, form({ [`poids_${A}`]: "1" }))).toEqual({
      status: "error",
      message: "Donnez un nom au modèle.",
    });
    expect(await analytics.createAxisTemplateAction(C, "x1", false, IDLE, form({ name: "50/50" }))).toEqual({
      status: "error",
      message: "Indiquez un poids pour au moins une valeur, ou choisissez un modèle.",
    });
    expect(await analytics.createAxisTemplateAction(C, "x1", true, IDLE, form({ name: "50/50", [`poids_${A}`]: "x" }))).toEqual({
      status: "error",
      message: "Weights must be whole numbers between 0 and 1,000,000.",
    });
    expect(sent).toEqual([]);
  });

  it("modèle : poids transmis par valeur d'axe", async () => {
    const sent = stubApi(() => ({ status: 201, body: {} }));
    expect(await analytics.createAxisTemplateAction(C, "x1", true, IDLE, form({ name: "Moitié", [`poids_${A}`]: "1", [`poids_${B}`]: "1" }))).toEqual({
      status: "success",
      message: "Template created.",
    });
    expect(sent[0]?.body).toEqual({
      name: "Moitié",
      weights: [
        { value_id: A, weight: 1 },
        { value_id: B, weight: 1 },
      ],
    });
  });

  it("première ventilation : le modèle choisi remplace les poids saisis", async () => {
    const sent = stubApi(() => ({ status: 201, body: {} }));
    expect(await analytics.saveAxisAllocationAction(target, false, IDLE, form({ template_id: "t1", [`poids_${A}`]: "x" }))).toEqual({
      status: "success",
      message: "Ligne ventilée sur l'axe.",
    });
    expect(sent[0]).toEqual({ method: "POST", path: `${base}/axes/x1/lines/l1/allocation`, body: { template_id: "t1" } });
  });

  it("correction sur l'axe : motif exigé après des poids valides", async () => {
    const sent = stubApi();
    const corrected = { ...target, expectedVersion: 3 };
    expect(await analytics.saveAxisAllocationAction(corrected, true, IDLE, form({}))).toEqual({
      status: "error",
      message: "Give a weight to at least one value, or choose a template.",
    });
    expect(await analytics.saveAxisAllocationAction(corrected, true, IDLE, form({ [`poids_${A}`]: "2" }))).toEqual({
      status: "error",
      message: "Give a reason (3 to 500 characters).",
    });
    expect(sent).toEqual([]);
    expect(await analytics.saveAxisAllocationAction(corrected, false, IDLE, form({ [`poids_${A}`]: "2", reason: "Reclassement" }))).toEqual({
      status: "success",
      message: "Ventilation de l'axe corrigée.",
    });
    expect(sent[0]).toEqual({
      method: "POST",
      path: `${base}/axes/x1/lines/l1/allocation/corrections`,
      body: { weights: [{ value_id: A, weight: 2 }], reason: "Reclassement", expected_version: 3 },
    });
  });
});
