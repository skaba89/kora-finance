import { beforeEach, describe, expect, it, vi } from "vitest";

import type { PhotoMeta, QueueItem, SyncOutcome } from "./model";

// Stockage de l'appareil simulé en mémoire : seules les règles de synchronisation sont testées
// ici (le chiffrement et IndexedDB relèvent de l'E2E hors connexion).
const db = vi.hoisted(() => ({
  items: new Map<string, QueueItem>(),
  photos: new Map<string, PhotoMeta>(),
  bytes: new Map<string, ArrayBuffer>(),
}));
vi.mock("./store", () => ({
  listItems: async (userId: string) => [...db.items.values()].filter((i) => i.userId === userId),
  getItem: async (userId: string, id: string) => {
    const item = db.items.get(id);
    return item && item.userId === userId ? item : null;
  },
  putItem: async (item: QueueItem) => void db.items.set(item.id, item),
  deleteItem: async (id: string) => void db.items.delete(id),
  listPhotos: async () => [...db.photos.values()],
  readPhoto: async (_: string, id: string) => db.bytes.get(id) ?? null,
  deletePhoto: async (id: string) => {
    db.photos.delete(id);
    db.bytes.delete(id);
  },
  rejectPhoto: async (_: string, id: string, message: string) => {
    const photo = db.photos.get(id);
    if (photo) db.photos.set(id, { ...photo, status: "rejected", message });
  },
}));

const { syncPending } = await import("./sync");
type SendPhoto = import("./sync").SendPhoto;

const NOW = new Date("2027-03-20T12:00:00Z");
const now = () => NOW;

function item(id: string, createdAt: string, extra: Partial<QueueItem> = {}): QueueItem {
  return {
    id,
    userId: "u1",
    companyId: "c1",
    createdAt,
    updatedAt: createdAt,
    status: "pending",
    kind: "guided",
    payload: { operation: "depense_payee", entry_date: "2027-03-19", amount: "1000", label: id } as never,
    ...extra,
  } as QueueItem;
}

function photo(id: string, itemId: string, createdAt = "2027-03-19T10:00:00Z"): PhotoMeta {
  db.bytes.set(id, new TextEncoder().encode(id).buffer as ArrayBuffer);
  return { id, itemId, companyId: "c1", name: `${id}.jpg`, type: "image/jpeg", size: 2, createdAt, status: "pending" };
}

function add(...entries: (QueueItem | PhotoMeta)[]) {
  for (const entry of entries) {
    if ("itemId" in entry) db.photos.set(entry.id, entry);
    else db.items.set(entry.id, entry);
  }
}

const noPhoto = vi.fn(async () => ({ status: "sent" as const }));

beforeEach(() => {
  db.items.clear();
  db.photos.clear();
  db.bytes.clear();
  noPhoto.mockClear();
});

describe("synchronisation des saisies hors connexion", () => {
  it("envoi dans l'ordre de saisie ; brouillon créé ou refus conservé avec son motif", async () => {
    add(item("s2", "2027-03-19T10:00:00Z"), item("s1", "2027-03-19T09:00:00Z"), item("s3", "2027-03-19T11:00:00Z"));
    const order: string[] = [];
    const send = vi.fn(async (entry: QueueItem): Promise<SyncOutcome> => {
      order.push(entry.id);
      return entry.id === "s2"
        ? { status: "rejected", message: "Période verrouillée.", errors: ["date"] }
        : { status: "synced", entryId: `e-${entry.id}` };
    });
    const report = await syncPending("u1", send, noPhoto, now);
    expect(order).toEqual(["s1", "s2", "s3"]);
    expect(report).toEqual({ synced: 2, rejected: 1, photosSent: 0, photosRejected: 0, stopped: null });
    expect(db.items.get("s1")).toMatchObject({ status: "synced", entryId: "e-s1", syncedAt: NOW.toISOString() });
    expect(db.items.get("s2")).toMatchObject({ status: "rejected", message: "Période verrouillée.", errors: ["date"] });
  });

  it.each([
    ["auth", { status: "auth" }, "auth"],
    ["retry", { status: "retry" }, "offline"],
  ] as const)("réponse %s : arrêt immédiat, saisie restante intacte", async (_, outcome, stopped) => {
    add(item("s1", "2027-03-19T09:00:00Z"), item("s2", "2027-03-19T10:00:00Z"));
    const send = vi.fn(async () => outcome as SyncOutcome);
    const report = await syncPending("u1", send, noPhoto, now);
    expect(report.stopped).toBe(stopped);
    expect(send).toHaveBeenCalledTimes(1);
    expect(db.items.get("s1")?.status).toBe("pending");
    expect(db.items.get("s2")?.status).toBe("pending");
  });

  it("Server Action injoignable : traité comme hors connexion, on réessaiera", async () => {
    add(item("s1", "2027-03-19T09:00:00Z"));
    const report = await syncPending("u1", async () => Promise.reject(new Error("réseau")), noPhoto, now);
    expect(report.stopped).toBe("offline");
    expect(db.items.get("s1")?.status).toBe("pending");
  });

  it("saisie retirée pendant l'envoi : elle n'est pas recréée sur l'appareil", async () => {
    add(item("s1", "2027-03-19T09:00:00Z"));
    const send = vi.fn(async (): Promise<SyncOutcome> => {
      db.items.delete("s1");
      return { status: "synced", entryId: "e1" };
    });
    expect((await syncPending("u1", send, noPhoto, now)).synced).toBe(1);
    expect(db.items.has("s1")).toBe(false);
  });

  it("saisies d'un autre utilisateur de l'appareil ignorées", async () => {
    add(item("s1", "2027-03-19T09:00:00Z", { userId: "u2" }));
    const send = vi.fn();
    expect((await syncPending("u1", send, noPhoto, now)).synced).toBe(0);
    expect(send).not.toHaveBeenCalled();
  });

  it("saisies synchronisées depuis plus de 7 jours effacées, sauf si une photo reste", async () => {
    const old = { status: "synced" as const, entryId: "e", syncedAt: "2027-03-12T12:00:00Z" };
    add(
      item("vieille", "2027-03-01T09:00:00Z", old),
      item("avec-photo", "2027-03-01T09:00:00Z", old),
      item("recente", "2027-03-15T09:00:00Z", { ...old, syncedAt: "2027-03-14T12:00:00Z" }),
      { ...photo("p1", "avec-photo"), status: "rejected", message: "format" },
    );
    await syncPending("u1", vi.fn(), noPhoto, now);
    expect([...db.items.keys()].sort()).toEqual(["avec-photo", "recente"]);
  });
});

describe("synchronisation des photos de pièces", () => {
  it("photos envoyées pour le brouillon créé à l'instant ; envoyée = effacée de l'appareil", async () => {
    add(item("s1", "2027-03-19T09:00:00Z"), photo("p2", "s1", "2027-03-19T10:00:00Z"), photo("p1", "s1", "2027-03-19T09:30:00Z"));
    const sent: string[] = [];
    const sendPhoto = vi.fn(async ({ item: entry, photo: meta, bytes }: Parameters<SendPhoto>[0]) => {
      sent.push(`${entry.entryId}:${meta.id}:${new TextDecoder().decode(bytes)}`);
      return { status: "sent" as const };
    });
    const report = await syncPending("u1", async () => ({ status: "synced", entryId: "e1" }), sendPhoto, now);
    expect(sent).toEqual(["e1:p1:p1", "e1:p2:p2"]);
    expect(report).toMatchObject({ synced: 1, photosSent: 2, photosRejected: 0, stopped: null });
    expect(db.photos.size).toBe(0);
  });

  it("photo refusée : gardée avec le motif ; saisie refusée : aucune photo envoyée", async () => {
    add(
      item("s1", "2027-03-19T09:00:00Z", { status: "synced", entryId: "e1", syncedAt: "2027-03-19T12:00:00Z" }),
      photo("p1", "s1"),
      item("s2", "2027-03-19T10:00:00Z", { status: "rejected", message: "x" }),
      photo("p2", "s2"),
    );
    const sendPhoto = vi.fn(async () => ({ status: "rejected" as const, message: "Type non accepté." }));
    const report = await syncPending("u1", vi.fn(), sendPhoto, now);
    expect(sendPhoto).toHaveBeenCalledTimes(1);
    expect(report.photosRejected).toBe(1);
    expect(db.photos.get("p1")).toMatchObject({ status: "rejected", message: "Type non accepté." });
    expect(db.photos.get("p2")?.status).toBe("pending");
  });

  it("photo retirée pendant la synchronisation : ignorée ; panne : arrêt, photo gardée", async () => {
    const synced = { status: "synced" as const, entryId: "e1", syncedAt: "2027-03-19T12:00:00Z" };
    add(item("s1", "2027-03-19T09:00:00Z", synced), photo("p1", "s1", "2027-03-19T09:00:00Z"), photo("p2", "s1", "2027-03-19T10:00:00Z"));
    db.bytes.delete("p1");
    const sendPhoto = vi.fn(async () => Promise.reject(new Error("réseau")));
    const report = await syncPending("u1", vi.fn(), sendPhoto, now);
    expect(sendPhoto).toHaveBeenCalledTimes(1);
    expect(report.stopped).toBe("offline");
    expect(db.photos.get("p2")?.status).toBe("pending");
  });

  it("session expirée pendant l'envoi des photos : arrêt « auth »", async () => {
    add(item("s1", "2027-03-19T09:00:00Z", { status: "synced", entryId: "e1", syncedAt: "2027-03-19T12:00:00Z" }), photo("p1", "s1"));
    const report = await syncPending("u1", vi.fn(), async () => ({ status: "auth" }), now);
    expect(report).toMatchObject({ stopped: "auth", photosSent: 0 });
    expect(db.photos.has("p1")).toBe(true);
  });
});

describe("verrou entre onglets", () => {
  it("Web Locks disponible : envoi sous un verrou propre à l'utilisateur", async () => {
    const request = vi.fn(async (_name: string, run: () => Promise<unknown>) => run());
    vi.stubGlobal("navigator", { ...navigator, locks: { request } });
    add(item("s1", "2027-03-19T09:00:00Z"));
    await syncPending("u1", async () => ({ status: "synced", entryId: "e1" }), noPhoto, now);
    expect(request).toHaveBeenCalledWith("kora-offline-sync:u1", expect.any(Function));
    expect(db.items.get("s1")?.status).toBe("synced");
    vi.unstubAllGlobals();
  });
});
