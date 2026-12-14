/**
 * Présentation des suggestions de la lecture assistée d'une pièce (phase 7, lot 7A).
 * Les montants restent des chaînes de chiffres (unités mineures GNF) : formatés en
 * BigInt, jamais convertis en flottant. Une valeur mal formée est ignorée à l'affichage
 * plutôt que de faire échouer la page (l'API ne renvoie que des chiffres).
 */

import { formatDate, formatMoney } from "@/lib/format";
import type { Locale } from "@/lib/i18n/config";

const DIGITS = /^\d{1,18}$/;
const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

export type ReadingSuggestionsView = {
  dates: string[];
  amounts: string[];
  accounts: string[];
};

export function readingSuggestionsView(
  suggestions: { dates?: string[] | null; amounts?: string[] | null; accounts?: string[] | null } | null | undefined,
  locale: Locale,
): ReadingSuggestionsView {
  return {
    dates: (suggestions?.dates ?? []).filter((d) => ISO_DATE.test(d)).map((d) => formatDate(d, locale)),
    amounts: (suggestions?.amounts ?? [])
      .filter((a) => DIGITS.test(a))
      .map((a) => formatMoney(BigInt(a), "GNF", locale)),
    accounts: (suggestions?.accounts ?? []).filter((a) => /^\d{1,8}$/.test(a)),
  };
}

/** « 94 % » en français (espace insécable), « 94% » en anglais. */
export function formatConfidence(pct: number, locale: Locale): string {
  return locale === "fr" ? `${pct} %` : `${pct}%`;
}
