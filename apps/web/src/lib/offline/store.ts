import { newKey, type Sealed, seal, sealBytes, unseal, unsealBytes } from "./crypto";
import type { PhotoMeta, QueueItem, Snapshot } from "./model";

/**
 * Stockage de la saisie hors connexion dans IndexedDB (navigateur uniquement).
 *
 * - `keys`      : clé AES non exportable de chaque utilisateur de l'appareil ;
 * - `snapshots` : données d'un dossier pour saisir (chiffrées), clé « user:company » ;
 * - `queue`     : saisies en attente, refusées ou synchronisées (chiffrées) ;
 * - `photos`    : photos de pièces rattachées à une saisie (description et contenu
 *                 chiffrés séparément), effacées une fois envoyées ;
 * - `meta`      : dernier utilisateur connecté sur cet appareil (hors connexion, seule
 *                 sa file est montrée ; celle d'un autre compte reste invisible).
 * Seuls les identifiants, le statut et les dates restent en clair (index et purge).
 */

const DB_NAME = "kora-offline";
const VERSION = 2;
const CHANNEL = "kora-offline";

type SnapshotRecord = { key: string; userId: string; companyId: string; expiresAt: string } & Sealed;
type QueueRecord = { id: string; userId: string; companyId: string; status: QueueItem["status"] } & Sealed;
type PhotoRecord = {
  id: string;
  userId: string;
  itemId: string;
  companyId: string;
  status: PhotoMeta["status"];
  meta: Sealed;
  content: Sealed;
};

/** Saisie hors connexion possible : IndexedDB et WebCrypto exigent un contexte HTTPS. */
export function offlineSupported(): boolean {
  return (
    typeof window !== "undefined" &&
    window.isSecureContext &&
    typeof indexedDB !== "undefined" &&
    typeof crypto !== "undefined" &&
    crypto.subtle !== undefined
  );
}

let opening: Promise<IDBDatabase> | null = null;

function database(): Promise<IDBDatabase> {
  opening ??= new Promise((resolve, reject) => {
    const request = indexedDB.open(DB_NAME, VERSION);
    request.onupgradeneeded = (event) => {
      const db = request.result;
      // Mise à niveau progressive : les données d'une version antérieure sont conservées.
      if (event.oldVersion < 1) {
        db.createObjectStore("meta");
        db.createObjectStore("keys");
        db.createObjectStore("snapshots", { keyPath: "key" }).createIndex("userId", "userId");
        db.createObjectStore("queue", { keyPath: "id" }).createIndex("userId", "userId");
      }
      if (event.oldVersion < 2) {
        const photos = db.createObjectStore("photos", { keyPath: "id" });
        photos.createIndex("userId", "userId");
        photos.createIndex("itemId", "itemId");
      }
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => {
      opening = null;
      reject(request.error ?? new Error("IndexedDB indisponible"));
    };
  });
  return opening;
}

function done<T>(request: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error ?? new Error("Opération IndexedDB refusée"));
  });
}

async function store(name: string, mode: IDBTransactionMode = "readonly"): Promise<IDBObjectStore> {
  return (await database()).transaction(name, mode).objectStore(name);
}

/** Prévient les autres onglets et composants qu'il faut relire la file. */
export function notifyChange(): void {
  if (typeof BroadcastChannel === "undefined") return;
  const channel = new BroadcastChannel(CHANNEL);
  channel.postMessage("changed");
  channel.close();
  window.dispatchEvent(new Event(CHANNEL));
}

export function onChange(listener: () => void): () => void {
  window.addEventListener(CHANNEL, listener);
  const channel = typeof BroadcastChannel === "undefined" ? null : new BroadcastChannel(CHANNEL);
  if (channel) channel.onmessage = listener;
  return () => {
    window.removeEventListener(CHANNEL, listener);
    channel?.close();
  };
}

export async function setCurrentUser(userId: string): Promise<void> {
  await done((await store("meta", "readwrite")).put(userId, "currentUser"));
}

export async function currentUser(): Promise<string | null> {
  const value: unknown = await done((await store("meta")).get("currentUser"));
  return typeof value === "string" ? value : null;
}

const keyRequests = new Map<string, Promise<CryptoKey>>();

/**
 * Clé de l'utilisateur, créée au premier besoin. Lecture et création dans une même
 * transaction : deux onglets ne peuvent pas chacun écrire une clé (la seconde rendrait
 * illisible ce qui a été chiffré avec la première).
 */
function userKey(userId: string): Promise<CryptoKey> {
  let request = keyRequests.get(userId);
  if (!request) {
    request = (async () => {
      const existing: unknown = await done((await store("keys")).get(userId));
      if (existing instanceof CryptoKey) return existing;
      const fresh = await newKey();
      const keys = await store("keys", "readwrite");
      const found: unknown = await done(keys.get(userId));
      if (found instanceof CryptoKey) return found;
      await done(keys.add(fresh, userId));
      return fresh;
    })();
    request.catch(() => keyRequests.delete(userId));
    keyRequests.set(userId, request);
  }
  return request;
}

const snapshotKey = (userId: string, companyId: string) => `${userId}:${companyId}`;
const snapshotAad = (key: string) => `kora-offline:v1:snapshot:${key}`;
const itemAad = (userId: string, id: string) => `kora-offline:v1:queue:${userId}:${id}`;

export async function saveSnapshot(snapshot: Snapshot): Promise<void> {
  const key = snapshotKey(snapshot.userId, snapshot.companyId);
  const sealed = await seal(await userKey(snapshot.userId), snapshotAad(key), snapshot);
  const record: SnapshotRecord = {
    key,
    userId: snapshot.userId,
    companyId: snapshot.companyId,
    expiresAt: snapshot.expiresAt,
    ...sealed,
  };
  await done((await store("snapshots", "readwrite")).put(record));
  notifyChange();
}

async function openSnapshot(record: SnapshotRecord): Promise<Snapshot> {
  return unseal<Snapshot>(await userKey(record.userId), snapshotAad(record.key), record);
}

export async function getSnapshot(userId: string, companyId: string): Promise<Snapshot | null> {
  const record = (await done((await store("snapshots")).get(snapshotKey(userId, companyId)))) as SnapshotRecord | undefined;
  return record ? openSnapshot(record) : null;
}

export async function listSnapshots(userId: string): Promise<Snapshot[]> {
  const records = (await done((await store("snapshots")).index("userId").getAll(userId))) as SnapshotRecord[];
  return Promise.all(records.map(openSnapshot));
}

export async function deleteSnapshot(userId: string, companyId: string): Promise<void> {
  await done((await store("snapshots", "readwrite")).delete(snapshotKey(userId, companyId)));
  notifyChange();
}

export async function putItem(item: QueueItem): Promise<void> {
  const sealed = await seal(await userKey(item.userId), itemAad(item.userId, item.id), item);
  const record: QueueRecord = { id: item.id, userId: item.userId, companyId: item.companyId, status: item.status, ...sealed };
  await done((await store("queue", "readwrite")).put(record));
  notifyChange();
}

async function openItem(record: QueueRecord): Promise<QueueItem> {
  return unseal<QueueItem>(await userKey(record.userId), itemAad(record.userId, record.id), record);
}

export async function getItem(userId: string, id: string): Promise<QueueItem | null> {
  const record = (await done((await store("queue")).get(id))) as QueueRecord | undefined;
  return record && record.userId === userId ? openItem(record) : null;
}

export async function listItems(userId: string, companyId?: string): Promise<QueueItem[]> {
  const records = (await done((await store("queue")).index("userId").getAll(userId))) as QueueRecord[];
  const items = await Promise.all(records.filter((r) => !companyId || r.companyId === companyId).map(openItem));
  return items.sort((a, b) => b.createdAt.localeCompare(a.createdAt));
}

/** Supprime une saisie et ses photos, dans une même transaction. */
export async function deleteItem(id: string): Promise<void> {
  const tx = (await database()).transaction(["queue", "photos"], "readwrite");
  tx.objectStore("queue").delete(id);
  const photos = tx.objectStore("photos");
  for (const key of await done(photos.index("itemId").getAllKeys(id))) photos.delete(key);
  await completed(tx);
  notifyChange();
}

/** Nombre de saisies pas encore devenues des brouillons (en attente ou refusées). */
export async function unsyncedCount(userId: string): Promise<number> {
  const records = (await done((await store("queue")).index("userId").getAll(userId))) as QueueRecord[];
  return records.filter((r) => r.status !== "synced").length;
}

const photoAad = (record: Pick<PhotoRecord, "userId" | "itemId" | "id">, part: "meta" | "content") =>
  `kora-offline:v1:photo:${record.userId}:${record.itemId}:${record.id}:${part}`;

type StoredMeta = Pick<PhotoMeta, "name" | "type" | "size" | "createdAt" | "message">;

/** Range une photo (déjà réduite) rattachée à la saisie `itemId`. */
export async function putPhoto(
  userId: string,
  companyId: string,
  itemId: string,
  id: string,
  file: { name: string; type: string; size: number; bytes: ArrayBuffer },
): Promise<void> {
  const key = await userKey(userId);
  const ids = { userId, itemId, id };
  const meta: StoredMeta = { name: file.name, type: file.type, size: file.size, createdAt: new Date().toISOString() };
  const record: PhotoRecord = {
    ...ids,
    companyId,
    status: "pending",
    meta: await seal(key, photoAad(ids, "meta"), meta),
    content: await sealBytes(key, photoAad(ids, "content"), file.bytes),
  };
  await done((await store("photos", "readwrite")).put(record));
  notifyChange();
}

async function openPhoto(record: PhotoRecord): Promise<PhotoMeta> {
  const meta = await unseal<StoredMeta>(await userKey(record.userId), photoAad(record, "meta"), record.meta);
  return { ...meta, id: record.id, itemId: record.itemId, companyId: record.companyId, status: record.status };
}

/** Photos de l'utilisateur (description seulement), éventuellement d'un seul dossier. */
export async function listPhotos(userId: string, companyId?: string): Promise<PhotoMeta[]> {
  const records = (await done((await store("photos")).index("userId").getAll(userId))) as PhotoRecord[];
  const photos = await Promise.all(records.filter((r) => !companyId || r.companyId === companyId).map(openPhoto));
  return photos.sort((a, b) => a.createdAt.localeCompare(b.createdAt));
}

/** Contenu déchiffré d'une photo de l'utilisateur ; null si elle n'existe plus. */
export async function readPhoto(userId: string, id: string): Promise<ArrayBuffer | null> {
  const record = (await done((await store("photos")).get(id))) as PhotoRecord | undefined;
  if (!record || record.userId !== userId) return null;
  return unsealBytes(await userKey(userId), photoAad(record, "content"), record.content);
}

/** Photo refusée par le serveur : conservée avec le motif, jusqu'à ce que la personne la retire. */
export async function rejectPhoto(userId: string, id: string, message: string): Promise<void> {
  const photos = await store("photos", "readwrite");
  const record = (await done(photos.get(id))) as PhotoRecord | undefined;
  if (!record || record.userId !== userId) return;
  const meta = await openPhoto(record);
  const stored: StoredMeta = { name: meta.name, type: meta.type, size: meta.size, createdAt: meta.createdAt, message };
  const sealed = await seal(await userKey(userId), photoAad(record, "meta"), stored);
  // La transaction précédente s'est close pendant le chiffrement : nouvelle écriture.
  await done((await store("photos", "readwrite")).put({ ...record, status: "rejected", meta: sealed }));
  notifyChange();
}

export async function deletePhoto(id: string): Promise<void> {
  await done((await store("photos", "readwrite")).delete(id));
  notifyChange();
}

/** Photos encore sur l'appareil (pas encore envoyées, ou refusées). */
export async function unsentPhotoCount(userId: string): Promise<number> {
  return done((await store("photos")).index("userId").count(userId));
}

function completed(tx: IDBTransaction): Promise<void> {
  return new Promise<void>((resolve, reject) => {
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error ?? new Error("Opération IndexedDB refusée"));
    tx.onabort = () => reject(tx.error ?? new Error("Opération IndexedDB annulée"));
  });
}

/** Efface tout ce que l'appareil conserve pour cet utilisateur (déconnexion). */
export async function purgeUser(userId: string): Promise<void> {
  const db = await database();
  keyRequests.delete(userId);
  const tx = db.transaction(["keys", "snapshots", "queue", "photos", "meta"], "readwrite");
  tx.objectStore("keys").delete(userId);
  for (const name of ["snapshots", "queue", "photos"] as const) {
    const index = tx.objectStore(name).index("userId");
    const keys = await done(index.getAllKeys(userId));
    for (const key of keys) tx.objectStore(name).delete(key);
  }
  const current: unknown = await done(tx.objectStore("meta").get("currentUser"));
  if (current === userId) tx.objectStore("meta").delete("currentUser");
  await completed(tx);
  notifyChange();
}
