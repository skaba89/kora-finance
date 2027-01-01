import type { components } from "@/lib/api/schema";
import { formatDate } from "@/lib/format";
import type { Locale } from "@/lib/i18n/config";
import type { fr } from "@/lib/i18n/fr";
import { interpolate } from "@/lib/i18n/interpolate";

type Coverage = components["schemas"]["FiscalYearCoverageOut"];
type Texts = (typeof fr)["fiscalYearBanner"];

export type FiscalYearBannerContent = {
  tone: "warning" | "danger";
  message: string;
  /** Libellé du bouton de création de l'exercice proposé. */
  createLabel: string;
};

/** Alerte de fin d'exercice : rédige le bandeau, ou null s'il ne doit pas s'afficher.
 * Le serveur décide du niveau (seuil `ending_soon_days`, 45 jours) ; ce module ne fait
 * que rédiger le message et le libellé du bouton. */
export function fiscalYearBanner(coverage: Coverage, t: Texts, locale: Locale): FiscalYearBannerContent | null {
  if (coverage.level === "ok") return null;
  const start = coverage.proposed_start;
  const end = coverage.proposed_end;
  // Exercice civil (1er janvier – 31 décembre) : « Créer l'exercice 2027 ».
  const calendar = start.endsWith("-01-01") && end.endsWith("-12-31") && start.slice(0, 4) === end.slice(0, 4);
  const createLabel = calendar
    ? interpolate(t.createYear, { year: start.slice(0, 4) })
    : interpolate(t.createRange, { start: formatDate(start, locale), end: formatDate(end, locale) });
  if (coverage.level === "uncovered") return { tone: "danger", message: t.uncovered, createLabel };
  if (coverage.current_end === null) return null;
  return {
    tone: "warning",
    message: interpolate(t.ending, {
      date: formatDate(coverage.current_end, locale),
      days: Math.max(coverage.days_left ?? 0, 0),
    }),
    createLabel,
  };
}
