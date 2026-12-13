import type { components } from "@/lib/api/schema";

/** Présentation des périmètres commerciaux (P05-C), sans dépendance serveur ni client. */

type Offer = components["schemas"]["OfferOut"];
type Labels = (fr: string, en: string) => string;

/** Valeur d'option « version:code » : le code d'offre peut contenir « : ». */
export function offerValue(offer: Pick<Offer, "code" | "version">): string {
  return `${offer.version}:${offer.code}`;
}

export function parseOfferValue(value: string): { code: string; version: number } | null {
  const match = /^([1-9]\d{0,9}):(.+)$/s.exec(value);
  return match ? { version: Number(match[1]), code: match[2] as string } : null;
}

export function offerLabel(offer: Offer, label: Labels): string {
  const limit = (value: number | null) => value === null ? label("illimité", "unlimited") : String(value);
  return `${offer.code} v${offer.version} — ${label("dossiers", "companies")} : ${limit(offer.active_dossiers)}, ${label("collaborateurs", "collaborators")} : ${limit(offer.collaborators)}`;
}

export const SCOPE_STATUSES: Record<string, readonly [string, string]> = {
  scheduled: ["Programmé", "Scheduled"],
  active: ["En cours", "Active"],
  expired: ["Échu", "Expired"],
  closed: ["Clos", "Closed"],
};

const ACTIONS: Record<string, readonly [string, string]> = {
  opened: ["Abonnement ouvert", "Subscription opened"],
  offer_changed: ["Offre modifiée", "Plan changed"],
  end_date_changed: ["Date de fin modifiée", "End date changed"],
  closed: ["Abonnement clos", "Subscription closed"],
  dossier_attached: ["Dossier rattaché", "Company attached"],
  dossier_detached: ["Dossier détaché", "Company detached"],
  dossier_archived: ["Dossier archivé", "Company archived"],
  dossier_reactivated: ["Dossier réactivé", "Company reactivated"],
  quota_exceeded_observed: ["Dépassement observé (non bloqué)", "Overrun observed (not blocked)"],
  quota_refused: ["Refus : plafond atteint", "Refused: limit reached"],
};

export function scopeActionLabel(action: string, label: Labels): string {
  const names = ACTIONS[action];
  return names ? label(names[0], names[1]) : action;
}

/** Détail chiffré d'un événement, quand l'API en fournit un. */
export function scopeEventDetail(payload: Record<string, unknown>, label: Labels): string | null {
  const { used, limit, offer_code: code, offer_version: version, previous_offer_code: before,
    previous_offer_version: beforeVersion, previous_ends_on: from, ends_on: to } = payload;
  const parts: string[] = [];
  if (typeof before === "string" && typeof code === "string") {
    parts.push(`${before} v${String(beforeVersion)} → ${code} v${String(version)}`);
  }
  if (typeof from === "string" && typeof to === "string") parts.push(`${from} → ${to}`);
  if (typeof used === "number") {
    parts.push(`${label("consommation", "usage")} : ${used} / ${typeof limit === "number" ? limit : label("illimité", "unlimited")}`);
  }
  return parts.length > 0 ? parts.join(" ; ") : null;
}
