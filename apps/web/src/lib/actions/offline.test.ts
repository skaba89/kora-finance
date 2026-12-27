import { afterEach, describe, expect, it, vi } from "vitest";

import { fr } from "@/lib/i18n/fr";
import { snapshotExpiry } from "@/lib/offline/model";
import { nextHeadersMock, sentHeaders, stubApi, type SentRequest } from "@/test/server-actions";

vi.mock("next/headers", () => nextHeadersMock());
vi.mock("next/cache", () => ({ refresh: vi.fn(), revalidatePath: vi.fn() }));
vi.mock("next/navigation", () => ({
  redirect: (url: string) => {
    throw new Error(`redirection:${url}`);
  },
  notFound: () => {
    throw new Error("introuvable");
  },
}));

const offline = await import("./offline");
const C = "11111111-1111-4111-8111-111111111111";
const ID = "22222222-2222-4222-8222-222222222222";
const J = "33333333-3333-4333-8333-333333333333";
const A = "44444444-4444-4444-8444-444444444444";
const E = "55555555-5555-4555-8555-555555555555";
const base = `/api/v1/companies/${C}`;

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
  vi.restoreAllMocks();
});

describe("préparation de la saisie hors connexion", () => {
  const company = (permissions: string[], archived: string | null = null) => ({
    company: { legal_name: "Boutique Kaloum", currency: "GNF", archived_at: archived },
    permissions,
  });

  function dossier(r: SentRequest, permissions = ["entries:write"], offlineStatus = "enabled", archived: string | null = null) {
    const path = r.path.split("?")[0];
    if (path === base) return { status: 200, body: company(permissions, archived) };
    if (path === `${base}/module-capabilities`) return { status: 200, body: [{ module: "offline", configured_status: offlineStatus }] };
    if (path === "/api/v1/auth/me") return { status: 200, body: { id: "u1" } };
    if (path === `${base}/journals`)
      return {
        status: 200,
        body: [
          { id: J, code: "VT", label: "Ventes", is_active: true, kind: "VENTES" },
          { id: "j-inactif", code: "XX", label: "Ancien", is_active: false, kind: "OPERATIONS_DIVERSES" },
        ],
      };
    if (path === `${base}/accounts`) return { status: 200, body: { items: [{ id: A, number: "571", label: "Caisse", class: 5 }], total: 1 } };
    if (path === `${base}/guided-entries/options`) return { status: 200, body: { natures: [] } };
    if (path === `${base}/fiscal-years`)
      return {
        status: 200,
        body: [
          { status: "OPEN", start_date: "2026-01-01", end_date: "2026-12-31", locked_until: "2026-06-30" },
          { status: "OPEN", start_date: "2027-01-01", end_date: "2027-12-31", locked_until: null },
          { status: "OPEN", start_date: "2025-01-01", end_date: "2025-12-31", locked_until: "2025-12-31" },
          { status: "CLOSED", start_date: "2024-01-01", end_date: "2024-12-31", locked_until: null },
        ],
      };
    return { status: 500, body: { detail: `route inattendue ${r.path}` } };
  }

  it("sans droit de saisie ou dossier archivé : refus", async () => {
    stubApi((r) => dossier(r, ["entries:read"]));
    expect(await offline.prepareOfflineAction(C)).toEqual({ status: "error", message: fr.offline.notAllowed });
    stubApi((r) => dossier(r, ["entries:write"], "enabled", "2026-11-30T00:00:00Z"));
    expect(await offline.prepareOfflineAction(C)).toEqual({ status: "error", message: fr.offline.notAllowed });
  });

  it("module hors connexion désactivé : refus", async () => {
    stubApi((r) => dossier(r, ["entries:write"], "disabled"));
    expect(await offline.prepareOfflineAction(C)).toEqual({ status: "error", message: fr.offline.moduleDisabled });
  });

  it("instantané : journaux actifs, comptes réduits, périodes saisissables seulement", async () => {
    stubApi((r) => dossier(r));
    const state = await offline.prepareOfflineAction(C);
    expect(state.status).toBe("success");
    const snapshot = (state as unknown as { data: { snapshot: Record<string, unknown> } }).data.snapshot;
    expect(snapshot).toMatchObject({
      version: 1,
      userId: "u1",
      companyId: C,
      companyName: "Boutique Kaloum",
      currency: "GNF",
      journals: [{ id: J, code: "VT", label: "Ventes" }],
      accounts: [{ id: A, number: "571", label: "Caisse" }],
      // Période verrouillée au 30 juin : saisie à partir du 1er juillet ; exercice
      // entièrement verrouillé et exercice clôturé exclus.
      openFiscalYears: [
        { start_date: "2026-07-01", end_date: "2026-12-31" },
        { start_date: "2027-01-01", end_date: "2027-12-31" },
      ],
      guided: { natures: [] },
    });
    expect(snapshot.expiresAt).toBe(snapshotExpiry(new Date(snapshot.fetchedAt as string)));
  });
});

describe("synchronisation d'une saisie", () => {
  const entry = {
    journal_id: J,
    entry_date: "2026-12-27",
    label: "Vente au comptant",
    reference: null,
    lines: [
      { account_id: A, debit: "5000", credit: "0", label: null },
      { account_id: A, debit: "0", credit: "5000", label: null },
    ],
  };
  const free = { companyId: C, id: ID, kind: "free" as const, payload: entry };

  it("identifiants non UUID ou contenu invalide : rejet sans appel", async () => {
    const sent = stubApi();
    const rejected = { status: "rejected", message: fr.offline.invalidItem, errors: [] };
    expect(await offline.syncOfflineItemAction({ ...free, companyId: "c1" })).toEqual(rejected);
    expect(await offline.syncOfflineItemAction({ ...free, payload: { ...entry, lines: "x" } })).toEqual(rejected);
    expect(await offline.syncOfflineItemAction({ ...free, kind: "guided", payload: { operation: "INVENTEE" } })).toEqual(rejected);
    expect(sent).toEqual([]);
  });

  it("brouillon créé avec l'identifiant de l'appareil et le marqueur serveur", async () => {
    const sent = stubApi(() => ({ status: 201, body: { id: E } }));
    expect(await offline.syncOfflineItemAction(free)).toEqual({ status: "synced", entryId: E });
    expect(sent[0]).toEqual({ method: "POST", path: `${base}/entries`, body: { ...entry, id: ID } });
    expect(sentHeaders[0]?.get("X-Kora-Offline-Sync")).toBe("1");
    expect(sentHeaders[0]?.get("Authorization")).toBe("Bearer jeton-essai");
  });

  it("saisie guidée : route dédiée", async () => {
    const sent = stubApi(() => ({ status: 201, body: { id: E } }));
    const guided = {
      operation: "VENTE_COMPTANT",
      entry_date: "2026-12-27",
      amount: "5000",
      vat_included: true,
      label: null,
      reference: null,
      nature_account_id: A,
      treasury_account_id: A,
    };
    expect(await offline.syncOfflineItemAction({ ...free, kind: "guided", payload: guided })).toEqual({ status: "synced", entryId: E });
    expect(sent[0]?.path).toBe(`${base}/guided-entries`);
    expect((sent[0]?.body as { id: string }).id).toBe(ID);
  });

  it("409 (deux onglets) : second essai qui renvoie le brouillon déjà créé", async () => {
    let calls = 0;
    const sent = stubApi(() => (++calls === 1 ? { status: 409, body: { detail: "En cours." } } : { status: 200, body: { id: E } }));
    expect(await offline.syncOfflineItemAction(free)).toEqual({ status: "synced", entryId: E });
    expect(sent).toHaveLength(2);
  });

  it.each([
    [401, { status: "auth" }],
    [429, { status: "retry" }],
    [503, { status: "retry" }],
  ])("réponse %i : %j", async (status, outcome) => {
    stubApi(() => ({ status, body: { detail: "x" } }));
    expect(await offline.syncOfflineItemAction(free)).toEqual(outcome);
  });

  it("refus métier : message et erreurs de l'API conservés (la saisie reste sur l'appareil)", async () => {
    stubApi(() => ({ status: 422, body: { detail: [{ msg: "période verrouillée" }] } }));
    expect(await offline.syncOfflineItemAction(free)).toEqual({
      status: "rejected",
      message: fr.common.unexpectedError,
      errors: ["période verrouillée"],
    });
  });

  it("API injoignable : nouvel essai plus tard, jamais d'abandon silencieux", async () => {
    vi.stubEnv("KORA_API_INTERNAL_URL", "http://api.essai");
    vi.stubGlobal("fetch", vi.fn(async () => Promise.reject(new Error("réseau coupé"))));
    const log = vi.spyOn(console, "error").mockImplementation(() => undefined);
    expect(await offline.syncOfflineItemAction(free)).toEqual({ status: "retry" });
    expect(log).toHaveBeenCalledOnce();
  });
});

describe("synchronisation d'une photo de pièce", () => {
  function photo(values: { companyId?: string; entryId?: string }, file?: File) {
    const data = new FormData();
    data.set("companyId", values.companyId ?? C);
    data.set("entryId", values.entryId ?? E);
    if (file) data.set("file", file);
    return data;
  }
  const jpeg = () => new File([new Uint8Array([0xff, 0xd8, 0xff])], "recu.jpg", { type: "image/jpeg" });

  it("contrôles avant envoi : identifiants, type, taille", async () => {
    const sent = stubApi();
    expect(await offline.syncOfflinePhotoAction(photo({ entryId: "e1" }, jpeg()))).toEqual({ status: "rejected", message: fr.offline.invalidItem });
    expect(await offline.syncOfflinePhotoAction(photo({}, new File(["x"], "a.exe", { type: "application/x-msdownload" })))).toEqual({
      status: "rejected",
      message: fr.offline.photoBadType,
    });
    expect(await offline.syncOfflinePhotoAction(photo({}))).toEqual({ status: "rejected", message: fr.offline.photoBadType });
    expect(await offline.syncOfflinePhotoAction(photo({}, new File([], "vide.jpg", { type: "image/jpeg" })))).toEqual({
      status: "rejected",
      message: fr.offline.photoTooBig,
    });
    expect(sent).toEqual([]);
  });

  it("envoi en corps brut avec son type ; statuts de reprise", async () => {
    const sent = stubApi(() => ({ status: 201, body: {} }));
    expect(await offline.syncOfflinePhotoAction(photo({}, jpeg()))).toEqual({ status: "sent" });
    expect(sent[0]?.path).toBe(`${base}/entries/${E}/attachments?filename=recu.jpg`);
    expect(sentHeaders[0]?.get("Content-Type")).toBe("image/jpeg");
    for (const [status, outcome] of [
      [401, { status: "auth" }],
      [500, { status: "retry" }],
      [415, { status: "rejected", message: "Type refusé." }],
    ] as const) {
      stubApi(() => ({ status, body: { detail: "Type refusé." } }));
      expect(await offline.syncOfflinePhotoAction(photo({}, jpeg()))).toEqual(outcome);
    }
  });
});
