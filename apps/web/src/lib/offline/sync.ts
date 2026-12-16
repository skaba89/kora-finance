import { applyOutcome, expiredSynced, type PhotoMeta, type PhotoOutcome, photosToSend, type QueueItem, type SyncOutcome, toSync } from "./model";
import { deleteItem, deletePhoto, getItem, listItems, listPhotos, putItem, readPhoto, rejectPhoto } from "./store";

export type SyncReport = {
  synced: number;
  rejected: number;
  /** Photos envoyées comme pièces justificatives / refusées par le serveur. */
  photosSent: number;
  photosRejected: number;
  stopped: "auth" | "offline" | null;
};

type Send = (item: QueueItem) => Promise<SyncOutcome>;
export type SendPhoto = (input: { item: QueueItem & { entryId: string }; photo: PhotoMeta; bytes: ArrayBuffer }) => Promise<PhotoOutcome>;

/**
 * Envoie les saisies en attente de l'utilisateur, une par une et dans l'ordre, puis les
 * photos des saisies devenues brouillons. S'arrête au premier problème de réseau (on
 * réessaiera) ou de session (il faut se reconnecter). Un verrou entre onglets (Web Locks)
 * évite deux envois simultanés ; même sans lui, l'identifiant de chaque saisie et
 * l'empreinte de chaque pièce empêchent tout doublon côté serveur.
 */
export async function syncPending(
  userId: string,
  send: Send,
  sendPhoto: SendPhoto,
  now: () => Date = () => new Date(),
): Promise<SyncReport> {
  const run = () => syncAll(userId, send, sendPhoto, now);
  if (typeof navigator !== "undefined" && navigator.locks) {
    return navigator.locks.request(`kora-offline-sync:${userId}`, run);
  }
  return run();
}

async function syncAll(userId: string, send: Send, sendPhoto: SendPhoto, now: () => Date): Promise<SyncReport> {
  const items = await listItems(userId);
  for (const old of expiredSynced(items, now(), await listPhotos(userId))) await deleteItem(old.id);

  const report: SyncReport = { synced: 0, rejected: 0, photosSent: 0, photosRejected: 0, stopped: null };
  for (const item of toSync(items)) {
    let outcome: SyncOutcome;
    try {
      outcome = await send(item);
    } catch {
      // Server Action injoignable (réseau coupé, serveur redémarré) : plus tard.
      outcome = { status: "retry" };
    }
    if (outcome.status === "auth" || outcome.status === "retry") {
      report.stopped = outcome.status === "auth" ? "auth" : "offline";
      return report;
    }
    const next = applyOutcome(item, outcome, now());
    // Saisie retirée pendant l'envoi : on ne la recrée pas sur l'appareil.
    if (next && (await getItem(userId, item.id))) await putItem(next);
    if (outcome.status === "synced") report.synced += 1;
    else report.rejected += 1;
  }

  // Photos : seulement pour des brouillons existants (y compris ceux créés à l'instant).
  for (const { item, photo } of photosToSend(await listItems(userId), await listPhotos(userId))) {
    const bytes = await readPhoto(userId, photo.id);
    if (!bytes) continue; // retirée pendant la synchronisation
    let outcome: PhotoOutcome;
    try {
      outcome = await sendPhoto({ item, photo, bytes });
    } catch {
      outcome = { status: "retry" };
    }
    if (outcome.status === "auth" || outcome.status === "retry") {
      report.stopped = outcome.status === "auth" ? "auth" : "offline";
      return report;
    }
    if (outcome.status === "sent") {
      // Pièce enregistrée par le serveur (ou déjà présente) : rien ne reste sur l'appareil.
      await deletePhoto(photo.id);
      report.photosSent += 1;
    } else {
      await rejectPhoto(userId, photo.id, outcome.message);
      report.photosRejected += 1;
    }
  }
  return report;
}
