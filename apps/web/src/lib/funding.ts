import type { components } from "@/lib/api/schema";

/** Dossier de financement partageable (phase 6, lot L1) : utilitaires purs. */
export type FundingKind = components["schemas"]["FundingDocumentKind"];

export const FUNDING_KINDS: readonly FundingKind[] = ["synthese", "etats-financiers", "tft", "balance"];

export const FUNDING_KIND_LABELS: Record<FundingKind, [string, string]> = {
  synthese: ["Synthèse de financement (PDF)", "Funding summary (PDF)"],
  "etats-financiers": ["États financiers (PDF)", "Financial statements (PDF)"],
  tft: ["Tableau des flux de trésorerie (PDF)", "Cash flow statement (PDF)"],
  balance: ["Balance générale (Excel)", "Trial balance (Excel)"],
};

/** Bornes de durée d'un lien, alignées sur l'API (`MAX_LINK_DAYS`, `DEFAULT_LINK_DAYS`). */
export const LINK_DAYS = { min: 1, max: 90, default: 30 } as const;

export function isFundingKind(value: string): value is FundingKind {
  return (FUNDING_KINDS as readonly string[]).includes(value);
}

const TOKEN = /^[A-Za-z0-9_-]{20,200}$/;

export function isShareToken(value: string): boolean {
  return TOKEN.test(value);
}

/**
 * Le jeton voyage dans le **fragment** (`/partage#jeton=…`) : le navigateur ne
 * l'envoie jamais au serveur, il n'apparaît donc dans aucun journal d'accès ni
 * en-tête Referer. Il est ensuite transmis dans le corps d'une requête POST.
 */
export function shareTokenFromHash(hash: string): string | null {
  const params = new URLSearchParams(hash.startsWith("#") ? hash.slice(1) : hash);
  const [value, ...others] = params.getAll("jeton");
  return value !== undefined && others.length === 0 && isShareToken(value) ? value : null;
}

export function shareUrl(origin: string, token: string): string {
  return `${origin.replace(/\/+$/, "")}/partage#jeton=${token}`;
}

/** Durée saisie (jours entiers) ; null si hors bornes. */
export function parseLinkDays(value: string): number | null {
  if (!/^\d{1,3}$/.test(value)) return null;
  const days = Number(value);
  return days >= LINK_DAYS.min && days <= LINK_DAYS.max ? days : null;
}

export type LinkStatus = "active" | "expired" | "revoked";

export function linkStatus(link: { expires_at: string; revoked_at: string | null }, now: Date): LinkStatus {
  if (link.revoked_at) return "revoked";
  return new Date(link.expires_at).getTime() <= now.getTime() ? "expired" : "active";
}

export function formatBytes(size: number, locale: "fr" | "en"): string {
  const unit = size >= 1024 * 1024 ? [1024 * 1024, locale === "en" ? "MB" : "Mo"] as const : [1024, locale === "en" ? "KB" : "Ko"] as const;
  const value = Math.max(1, Math.round(size / unit[0]));
  return `${value} ${unit[1]}`;
}
