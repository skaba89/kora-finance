import { afterEach, describe, expect, it, vi } from "vitest";

import { fr } from "@/lib/i18n/fr";
import { form, IDLE, nextHeadersMock, stubApi } from "@/test/server-actions";

vi.mock("next/headers", () => nextHeadersMock());
vi.mock("next/cache", () => ({ refresh: vi.fn(), revalidatePath: vi.fn() }));
vi.mock("next/navigation", () => ({
  redirect: (url: string) => {
    throw new Error(`redirection:${url}`);
  },
}));

const { guidedEntryAction } = await import("./guided");
const base = "/api/v1/companies/c1";
const ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";
const ENTRY = { amount: "1 475 000", entry_date: "2026-12-05", label: "Facture EDG" };

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("saisie guidée", () => {
  it("montant nul ou date invalide : refus sans appel", async () => {
    const sent = stubApi();
    expect(await guidedEntryAction("c1", "ACHAT_COMPTANT", 0, IDLE, form({ ...ENTRY, amount: "0" }))).toEqual({
      status: "error",
      message: fr.guided.invalidAmount,
    });
    expect(await guidedEntryAction("c1", "ACHAT_COMPTANT", 0, IDLE, form({ ...ENTRY, entry_date: "05/12/2026" }))).toEqual({
      status: "error",
      message: fr.guided.invalidDate,
    });
    expect(sent).toEqual([]);
  });

  it("aperçu : l'API construit l'écriture, rien n'est enregistré", async () => {
    const preview = { lines: [] };
    const sent = stubApi(() => ({ status: 200, body: preview }));
    expect(await guidedEntryAction("c1", "ACHAT_COMPTANT", 0, IDLE, form({ ...ENTRY, intent: "preview" }))).toEqual({
      status: "success",
      data: { preview },
    });
    expect(sent.map((r) => r.path)).toEqual([`${base}/guided-entries/preview`]);
    expect(sent[0]?.body).toMatchObject({ operation: "ACHAT_COMPTANT", amount: "1475000", vat_included: false });
  });

  it("brouillon idempotent : identifiant de l'appareil transmis, puis ouverture de l'écriture", async () => {
    const sent = stubApi(() => ({ status: 201, body: { id: "e1" } }));
    await expect(guidedEntryAction("c1", "ACHAT_COMPTANT", 0, IDLE, form({ ...ENTRY, intent: "draft", client_id: ID }))).rejects.toThrow(
      "redirection:/dossiers/c1/ecritures/e1",
    );
    expect(sent).toHaveLength(1);
    expect(sent[0]?.body).toMatchObject({ id: ID });
  });

  it("identifiant d'appareil invalide ignoré", async () => {
    const sent = stubApi(() => ({ status: 201, body: { id: "e1" } }));
    await expect(guidedEntryAction("c1", "ACHAT_COMPTANT", 0, IDLE, form({ ...ENTRY, client_id: "x" }))).rejects.toThrow("redirection:");
    expect(sent[0]?.body).toMatchObject({ id: null });
  });

  it("enregistrer et valider : validation refusée, brouillon ouvert pour correction", async () => {
    const sent = stubApi((r) =>
      r.path.endsWith("/post") ? { status: 409, body: { detail: "Période verrouillée.", code: "locked" } } : { status: 201, body: { id: "e2" } },
    );
    expect(await guidedEntryAction("c1", "ACHAT_COMPTANT", 0, IDLE, form({ ...ENTRY, intent: "post" }))).toMatchObject({
      status: "error",
      message: "Période verrouillée.",
      data: { entryId: "e2" },
    });
    expect(sent.map((r) => r.path)).toEqual([`${base}/guided-entries`, `${base}/entries/e2/post`]);
  });

  it("enregistrer et valider : succès, ouverture de l'écriture validée", async () => {
    stubApi(() => ({ status: 201, body: { id: "e3" } }));
    await expect(guidedEntryAction("c1", "ACHAT_COMPTANT", 0, IDLE, form({ ...ENTRY, intent: "post" }))).rejects.toThrow(
      "redirection:/dossiers/c1/ecritures/e3",
    );
  });

  it("refus de l'API à l'aperçu et à l'enregistrement", async () => {
    stubApi(() => ({ status: 422, body: { detail: "Compte manquant.", code: "invalid" } }));
    expect(await guidedEntryAction("c1", "ACHAT_COMPTANT", 0, IDLE, form({ ...ENTRY, intent: "preview" }))).toMatchObject({ status: "error" });
    expect(await guidedEntryAction("c1", "ACHAT_COMPTANT", 0, IDLE, form(ENTRY))).toMatchObject({ status: "error", message: "Compte manquant." });
  });
});
