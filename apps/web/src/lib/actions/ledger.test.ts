import { afterEach, describe, expect, it, vi } from "vitest";

import { fr } from "@/lib/i18n/fr";
import { form, IDLE, nextHeadersMock, stubApi } from "@/test/server-actions";

vi.mock("next/headers", () => nextHeadersMock());
vi.mock("next/cache", () => ({ refresh: vi.fn(), revalidatePath: vi.fn() }));
// `redirect` interrompt la Server Action : simulé par une erreur qui porte la cible.
vi.mock("next/navigation", () => ({
  redirect: (url: string) => {
    throw new Error(`redirection:${url}`);
  },
  notFound: () => {
    throw new Error("introuvable");
  },
}));

const ledger = await import("./ledger");
const C = "c1";
const base = `/api/v1/companies/${C}`;
const J = "11111111-1111-4111-8111-111111111111";
const A = "22222222-2222-4222-8222-222222222222";
const E = "33333333-3333-4333-8333-333333333333";
const CLIENT = "44444444-4444-4444-8444-444444444444";

const entry = {
  journal_id: J,
  entry_date: "2026-12-27",
  label: "Vente",
  reference: null,
  lines: [
    { account_id: A, debit: "1000", credit: "0", label: null },
    { account_id: A, debit: "0", credit: "1000", label: "Contrepartie" },
  ],
};

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("saisie d'une écriture", () => {
  it.each([
    ["JSON illisible", "{"],
    ["montant décimal", JSON.stringify({ ...entry, lines: [{ ...entry.lines[0], debit: "10.5" }] })],
    ["journal non UUID", JSON.stringify({ ...entry, journal_id: "VT" })],
  ])("%s : refus sans appel", async (_name, payload) => {
    const sent = stubApi();
    expect(await ledger.saveEntryAction(C, IDLE, form({ payload }))).toEqual({
      status: "error",
      message: fr.common.unexpectedError,
    });
    expect(sent).toEqual([]);
  });

  it("création idempotente (identifiant de l'éditeur) puis redirection vers l'écriture", async () => {
    const sent = stubApi(() => ({ status: 201, body: { id: E } }));
    await expect(
      ledger.saveEntryAction(C, IDLE, form({ payload: JSON.stringify(entry), client_id: CLIENT })),
    ).rejects.toThrow(`redirection:/dossiers/${C}/ecritures/${E}`);
    expect(sent).toEqual([{ method: "POST", path: `${base}/entries`, body: { ...entry, id: CLIENT } }]);
  });

  it("identifiant d'éditeur invalide : null, le serveur en crée un", async () => {
    const sent = stubApi(() => ({ status: 201, body: { id: E } }));
    await expect(ledger.saveEntryAction(C, IDLE, form({ payload: JSON.stringify(entry), client_id: "x" }))).rejects.toThrow();
    expect(sent[0]?.body).toEqual({ ...entry, id: null });
  });

  it("modification puis validation demandée", async () => {
    const sent = stubApi();
    await expect(
      ledger.saveEntryAction(C, IDLE, form({ payload: JSON.stringify(entry), entry_id: E, intent: "post" })),
    ).rejects.toThrow(`redirection:/dossiers/${C}/ecritures/${E}`);
    expect(sent.map((r) => [r.method, r.path])).toEqual([
      ["PUT", `${base}/entries/${E}`],
      ["POST", `${base}/entries/${E}/post`],
    ]);
  });

  it("validation refusée : le brouillon reste enregistré, l'éditeur garde son identifiant", async () => {
    stubApi((r) =>
      r.path.endsWith("/post") ? { status: 409, body: { detail: "Écriture déséquilibrée." } } : { status: 201, body: { id: E } },
    );
    expect(await ledger.saveEntryAction(C, IDLE, form({ payload: JSON.stringify(entry), intent: "post" }))).toEqual({
      status: "error",
      message: "Écriture déséquilibrée.",
      errors: [],
      data: { entryId: E },
    });
  });

  it("création refusée par l'API : pas de redirection", async () => {
    stubApi(() => ({ status: 422, body: { detail: [{ msg: "période verrouillée" }] } }));
    expect(await ledger.saveEntryAction(C, IDLE, form({ payload: JSON.stringify(entry) }))).toEqual({
      status: "error",
      message: fr.common.unexpectedError,
      errors: ["période verrouillée"],
    });
  });
});

describe("écritures, journaux, lettrage et exercices", () => {
  it("contre-passation : date transmise, redirection vers la nouvelle écriture", async () => {
    const sent = stubApi(() => ({ status: 201, body: { id: E } }));
    await expect(ledger.reverseEntryAction(C, "e0", IDLE, form({ entry_date: "2026-12-31" }))).rejects.toThrow(
      `redirection:/dossiers/${C}/ecritures/${E}`,
    );
    expect(sent[0]).toEqual({ method: "POST", path: `${base}/entries/e0/reversal`, body: { entry_date: "2026-12-31" } });
  });

  it("suppression d'un brouillon : retour à la liste", async () => {
    stubApi(() => ({ status: 204 }));
    await expect(ledger.deleteEntryAction(C, "e0", IDLE)).rejects.toThrow(`redirection:/dossiers/${C}/ecritures`);
  });

  it("journal : nature inconnue ramenée aux opérations diverses", async () => {
    const sent = stubApi(() => ({ status: 201, body: {} }));
    await ledger.createJournalAction(C, IDLE, form({ code: "BQ2", label: "Banque 2", kind: "TRESORERIE" }));
    await ledger.createJournalAction(C, IDLE, form({ code: "XX", label: "Autre", kind: "PIRATE" }));
    expect(sent.map((r) => (r.body as { kind: string }).kind)).toEqual(["TRESORERIE", "OPERATIONS_DIVERSES"]);
  });

  it("lettrage : seules les lignes à identifiant valide sont transmises", async () => {
    const sent = stubApi(() => ({ status: 201, body: {} }));
    const data = new FormData();
    for (const id of [E, "pas-un-uuid", CLIENT]) data.append("line_id", id);
    expect(await ledger.letterAction(C, A, IDLE, data)).toEqual({ status: "success" });
    expect(sent[0]?.body).toEqual({ account_id: A, line_ids: [E, CLIENT] });
  });

  it("lettrage automatique : nombre créé annoncé", async () => {
    stubApi(() => ({ status: 200, body: { created: 3 } }));
    expect(await ledger.autoLetterAction(C, A, IDLE)).toEqual({
      status: "success",
      message: fr.lettering.autoDone.replace("{count}", "3"),
    });
  });

  it("verrouillage : date vide = déverrouillage complet (null)", async () => {
    const sent = stubApi();
    await ledger.lockPeriodAction(C, "f1", IDLE, form({ locked_until: "2026-11-30" }));
    await ledger.lockPeriodAction(C, "f1", IDLE, form({ locked_until: "" }));
    await ledger.unlockPeriodAction(C, "f1", IDLE);
    expect(sent.map((r) => r.body)).toEqual([{ locked_until: "2026-11-30" }, { locked_until: null }, { locked_until: null }]);
  });

  const simple: [string, () => Promise<unknown>, string, string][] = [
    ["validation", () => ledger.postEntryAction(C, "e0", IDLE), "POST", "/entries/e0/post"],
    ["désactivation du journal", () => ledger.toggleJournalAction(C, "j1", false, IDLE), "PATCH", "/journals/j1"],
    ["délettrage", () => ledger.unletterAction(C, "l1", IDLE), "DELETE", "/letterings/l1"],
    ["clôture", () => ledger.closeFiscalYearAction(C, "f1", IDLE), "POST", "/fiscal-years/f1/closing"],
    ["réouverture", () => ledger.reopenFiscalYearAction(C, "f1", IDLE), "POST", "/fiscal-years/f1/reopening"],
  ];

  it.each(simple)("%s : bonne route", async (_name, run, method, path) => {
    const sent = stubApi(() => ({ status: method === "DELETE" ? 204 : 200, body: {} }));
    expect(await run()).toEqual({ status: "success" });
    expect(sent.map((r) => [r.method, r.path])).toEqual([[method, `${base}${path}`]]);
  });

  it.each(simple)("%s : l'erreur de l'API est rendue", async (_name, run) => {
    stubApi(() => ({ status: 409, body: { detail: "Exercice clôturé." } }));
    expect(await run()).toEqual({ status: "error", message: "Exercice clôturé.", errors: [] });
  });
});
