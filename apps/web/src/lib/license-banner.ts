import type { components } from "@/lib/api/schema";
import { formatDate } from "@/lib/format";
import type { Locale } from "@/lib/i18n/config";
import type { fr } from "@/lib/i18n/fr";
import { interpolate } from "@/lib/i18n/interpolate";

type Standing = components["schemas"]["LicenseStandingOut"];

/** D2-b : texte du bandeau de licence, ou null s'il ne doit pas s'afficher. Le serveur
 * décide de l'affichage (`banner`) ; ce module ne fait que rédiger le message. */
export function licenseBannerMessage(
  standing: Standing,
  t: (typeof fr)["licenseBanner"],
  locale: Locale,
): string | null {
  if (!standing.banner || standing.last_day === null) return null;
  const date = formatDate(standing.last_day, locale);
  const days = Math.max(standing.days_left ?? 0, 0);
  switch (standing.status) {
    case "trial":
      return interpolate(t.trial, { days, date });
    case "active":
      return interpolate(t.ending, { days, date });
    case "expired":
      return interpolate(t.expired, { date });
    case "suspended":
      return t.suspended;
    default:
      return null;
  }
}
