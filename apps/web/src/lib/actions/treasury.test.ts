import { afterEach, describe, expect, it, vi } from "vitest";

import { fr } from "@/lib/i18n/fr";
import { form, IDLE, nextHeadersMock, stubApi } from "@/test/server-actions";

vi.mock("next/headers", () => nextHeadersMock());
vi.mock("next/cache", () => ({ refresh: vi.fn(), revalidatePath: vi.fn() }));

const treasury = await import("./treasury");
const C = "c1";
const base = `/api/v1/companies/${C}`;
const saved = { status: "success", message: fr.common.saved };

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("comptes et mouvements de trésorerie", () => {
  it("nature de compte ou de mouvement inconnue : refus sans appel", async () => {
    const sent = stubApi();
    const error = { status: "error", message: fr.common.unexpectedError };
    expect(await treasury.createTreasuryAccountAction(C, IDLE, form({ kind: "COFFRE" }))).toEqual(error);
    expect(await treasury.recordTreasuryMovementAction(C, "a1", IDLE, form({ kind: "VIREMENT" }))).toEqual(error);
    expect(sent).toEqual([]);
  });

  it("compte Mobile Money : opérateur transmis ; banque : opérateur ignoré", async () => {
    const sent = stubApi(() => ({ status: 201, body: {} }));
    const values = { name: "Orange", gl_account_id: "g1", operator: "ORANGE", account_number_masked: "" };
    expect(await treasury.createTreasuryAccountAction(C, IDLE, form({ ...values, kind: "MOBILE_MONEY" }))).toEqual(saved);
    await treasury.createTreasuryAccountAction(C, IDLE, form({ ...values, kind: "BANQUE", account_number_masked: "****1234" }));
    expect(sent.map((r) => r.body)).toEqual([
      { name: "Orange", kind: "MOBILE_MONEY", gl_account_id: "g1", operator: "ORANGE" },
      { name: "Orange", kind: "BANQUE", gl_account_id: "g1", account_number_masked: "****1234" },
    ]);
  });

  it("mouvement et virement : montant transmis tel que saisi, vérifié par l'API", async () => {
    const sent = stubApi(() => ({ status: 201, body: {} }));
    const movement = { amount: "15000", movement_date: "2026-12-27", label: "Frais", counterpart_account_id: "g6" };
    expect(await treasury.recordTreasuryMovementAction(C, "a1", IDLE, form({ ...movement, kind: "FRAIS" }))).toEqual(saved);
    expect(
      await treasury.recordTreasuryTransferAction(
        C,
        IDLE,
        form({ source_account_id: "a1", target_account_id: "a2", amount: "500000", movement_date: "2026-12-27", label: "Alimentation caisse", reference: "V1" }),
      ),
    ).toEqual(saved);
    expect(sent).toEqual([
      { method: "POST", path: `${base}/treasury/accounts/a1/movements`, body: { kind: "FRAIS", ...movement } },
      {
        method: "POST",
        path: `${base}/treasury/transfers`,
        body: { source_account_id: "a1", target_account_id: "a2", amount: "500000", movement_date: "2026-12-27", label: "Alimentation caisse", reference: "V1" },
      },
    ]);
  });
});

describe("suggestions de contrepartie (lecture seule)", () => {
  it("libellé vide ou nature inconnue : aucune requête", async () => {
    const sent = stubApi();
    expect(await treasury.suggestCounterpartsAction(C, "   ", "DEPOT")).toEqual({ status: "ok", items: [] });
    expect(await treasury.suggestCounterpartsAction(C, "Loyer", "AUTRE")).toEqual({ status: "ok", items: [] });
    expect(sent).toEqual([]);
  });

  it("libellé tronqué à 200 caractères ; erreur de l'API signalée", async () => {
    const sent = stubApi(() => ({ status: 200, body: { items: [{ account_id: "g1" }] } }));
    expect(await treasury.suggestCounterpartsAction(C, `  ${"x".repeat(250)}`, "RETRAIT")).toEqual({
      status: "ok",
      items: [{ account_id: "g1" }],
    });
    expect(sent[0]?.path).toBe(`${base}/treasury/counterpart-suggestions?label=${"x".repeat(200)}&kind=RETRAIT`);
    stubApi(() => ({ status: 500, body: { detail: "panne" } }));
    expect(await treasury.suggestCounterpartsAction(C, "Loyer", "RETRAIT")).toEqual({ status: "error" });
  });
});

describe("relevés", () => {
  it("import sans fichier refusé", async () => {
    const sent = stubApi();
    expect(await treasury.importStatementAction(C, "a1", IDLE, new FormData())).toEqual({
      status: "error",
      message: fr.treasury.releves.noFile,
    });
    expect(sent).toEqual([]);
  });

  it("import : corps brut, nom du fichier en paramètre, nombre de lignes annoncé", async () => {
    const sent = stubApi(() => ({ status: 201, body: { line_count: 12 } }));
    const data = new FormData();
    data.set("file", new File(["date;montant\n"], "releve dec.csv", { type: "text/csv" }));
    const state = await treasury.importStatementAction(C, "a1", IDLE, data);
    expect(state).toEqual({ status: "success", message: fr.treasury.releves.imported.replace("{lines}", "12") });
    expect(sent[0]).toEqual({
      method: "POST",
      path: `${base}/treasury/accounts/a1/statements?filename=releve%20dec.csv`,
      body: "date;montant\n",
    });
  });

  it("lignes : ignorer, restaurer, défaire, rapprocher avec le mouvement du clic", async () => {
    const sent = stubApi();
    const line = `${base}/treasury/statements/s1/lines/l1`;
    expect(await treasury.ignoreStatementLineAction(C, "s1", "l1")).toEqual(saved);
    expect(await treasury.restoreStatementLineAction(C, "s1", "l1")).toEqual(saved);
    expect(await treasury.unmatchStatementLineAction(C, "s1", "l1")).toEqual(saved);
    expect(await treasury.matchStatementLineAction(C, "s1", "l1", "m9")).toEqual(saved);
    expect(sent).toEqual([
      { method: "POST", path: `${line}/ignore`, body: undefined },
      { method: "POST", path: `${line}/restore`, body: undefined },
      { method: "POST", path: `${line}/unmatch`, body: undefined },
      { method: "POST", path: `${line}/match`, body: { movement_id: "m9" } },
    ]);
  });

  it("suppression d'un relevé ; erreur de l'API rendue telle quelle", async () => {
    stubApi(() => ({ status: 204 }));
    expect(await treasury.deleteStatementAction(C, "s1")).toEqual({ status: "success", message: fr.treasury.releves.deleted });
    stubApi(() => ({ status: 409, body: { detail: "Relevé déjà rapproché." } }));
    expect(await treasury.deleteStatementAction(C, "s1")).toEqual({ status: "error", message: "Relevé déjà rapproché.", errors: [] });
    expect(await treasury.matchStatementLineAction(C, "s1", "l1", "m9")).toEqual({
      status: "error",
      message: "Relevé déjà rapproché.",
      errors: [],
    });
  });
});

describe("catégorisation par l'assistant IA (7C)", () => {
  it("assistant indisponible (503) : message dédié, pas l'erreur brute", async () => {
    stubApi(() => ({ status: 503, body: { detail: "moteur coupé" } }));
    expect(await treasury.requestStatementCategorizationAction(C, "s1", IDLE)).toEqual({
      status: "error",
      message: fr.treasury.ai.unavailable,
    });
  });

  it("demande puis application ligne par ligne du compte confirmé", async () => {
    const sent = stubApi(() => ({ status: 202, body: {} }));
    expect(await treasury.requestStatementCategorizationAction(C, "s1", IDLE)).toEqual({
      status: "success",
      message: fr.treasury.ai.requested,
    });
    expect(await treasury.applyStatementCategoryAction(C, "s1", "l1", "g6", IDLE)).toEqual({
      status: "success",
      message: fr.treasury.ai.applied,
    });
    expect(sent[1]).toEqual({
      method: "POST",
      path: `${base}/treasury/statements/s1/lines/l1/ai-apply`,
      body: { counterpart_account_id: "g6" },
    });
  });
});
