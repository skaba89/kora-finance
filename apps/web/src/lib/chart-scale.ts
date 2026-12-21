/**
 * Échelles des graphiques financiers, en BigInt de bout en bout : un montant n'est
 * jamais converti en flottant ; seule la position en pixels (déjà réduite à
 * l'intervalle 0…hauteur) devient un `number`.
 */

import { currencyDecimals } from "@/lib/format";
import type { Locale } from "@/lib/i18n/config";

/** Pas « rond » (1, 2 ou 5 × 10^n) qui découpe `span` en `target` intervalles au plus. */
export function niceStep(span: bigint, target = 4): bigint {
  const t = BigInt(Math.max(1, target));
  const abs = span < 0n ? -span : span;
  const raw = abs === 0n ? 1n : (abs + t - 1n) / t;
  let magnitude = 1n;
  while (magnitude * 10n <= raw) magnitude *= 10n;
  for (const m of [1n, 2n, 5n, 10n]) {
    if (m * magnitude >= raw) return m * magnitude;
  }
  return 10n * magnitude;
}

function floorDiv(a: bigint, b: bigint): bigint {
  const q = a / b;
  return a % b !== 0n && a < 0n ? q - 1n : q;
}

function ceilDiv(a: bigint, b: bigint): bigint {
  const q = a / b;
  return a % b !== 0n && a > 0n ? q + 1n : q;
}

export type Axis = { lo: bigint; hi: bigint; ticks: bigint[] };

/**
 * Axe vertical incluant toujours zéro (la ligne de base d'un montant), borné à des
 * graduations rondes. `values` vide ou nul partout : axe 0…1 sans graduation inutile.
 */
export function valueAxis(values: bigint[], target = 4): Axis {
  let min = 0n;
  let max = 0n;
  for (const v of values) {
    if (v < min) min = v;
    if (v > max) max = v;
  }
  if (min === max) return { lo: 0n, hi: 1n, ticks: [0n] };
  const step = niceStep(max - min, target);
  const lo = floorDiv(min, step) * step;
  const hi = ceilDiv(max, step) * step;
  const ticks: bigint[] = [];
  for (let v = lo; v <= hi; v += step) ticks.push(v);
  return { lo, hi, ticks };
}

/**
 * Position en pixels de `value` sur un axe vertical de `pixels` de haut (0 en haut,
 * `pixels` en bas). Calcul entier au centième de pixel, puis conversion.
 */
export function yPosition(value: bigint, axis: Axis, pixels: number): number {
  const span = axis.hi - axis.lo;
  if (span <= 0n) return pixels;
  const hundredths = ((axis.hi - value) * BigInt(Math.round(pixels * 100))) / span;
  return Number(hundredths) / 100;
}

const UNITS: Record<Locale, [bigint, string][]> = {
  fr: [[1_000_000_000_000n, "Bn"], [1_000_000_000n, "Md"], [1_000_000n, "M"], [1_000n, "k"]],
  en: [[1_000_000_000_000n, "T"], [1_000_000_000n, "bn"], [1_000_000n, "M"], [1_000n, "k"]],
};

/**
 * Montant abrégé pour les graduations (« 150 M », « 1,5 Md ») : unités majeures de la
 * devise, au dixième au plus, tronqué (jamais arrondi vers le haut). Réservé aux axes :
 * les montants exacts restent dans l'infobulle et le tableau.
 */
export function compactAmount(minorUnits: bigint, currency: string, locale: Locale = "fr"): string {
  const major = minorUnits / 10n ** BigInt(currencyDecimals(currency));
  const sign = major < 0n ? "-" : "";
  const abs = major < 0n ? -major : major;
  for (const [unit, suffix] of UNITS[locale]) {
    if (abs >= unit) {
      const tenths = (abs * 10n) / unit;
      const whole = tenths / 10n;
      const decimal = tenths % 10n;
      const head = new Intl.NumberFormat(locale === "fr" ? "fr-FR" : "en-GB").format(whole);
      const tail = decimal === 0n || whole >= 100n ? "" : `${locale === "fr" ? "," : "."}${decimal}`;
      return `${sign}${head}${tail}${locale === "fr" ? " " : ""}${suffix}`;
    }
  }
  return `${sign}${abs}`;
}
