import { amountInputValue } from "@/lib/amounts";

/**
 * Pré-remplissage de la saisie guidée par l'URL (lot 7G : phrase analysée par l'IA puis
 * contrôlée par Kora). L'URL est modifiable par n'importe qui : chaque valeur est donc
 * revalidée ici, et une valeur douteuse est simplement ignorée (champ laissé vide). Les
 * montants restent des chaînes de chiffres en unités mineures, jamais des nombres.
 */

export type PrefillParams = Record<string, string | string[] | undefined>;

export type PrefillChoices = {
  natures: { id: string }[] | null;
  treasury: { id: string }[] | null;
  target: { id: string }[] | null;
  parties: { id: string }[] | null;
  /** La TVA peut être cochée pour au moins une nature de l'opération. */
  vatAllowed: boolean;
};

export type GuidedPrefill = {
  entryDate: string | null;
  amount: string | null;
  natureId: string | null;
  treasuryId: string | null;
  targetId: string | null;
  partyId: string | null;
  vatIncluded: boolean;
  label: string | null;
  reference: string | null;
};

const MINOR_UNITS = /^[1-9]\d{0,17}$/;
const ISO_DATE = /^(\d{4})-(\d{2})-(\d{2})$/;

function single(params: PrefillParams, key: string): string | null {
  const value = params[key];
  return typeof value === "string" && value.length > 0 ? value : null;
}

/** Date ISO réelle (refuse 2026-02-30). */
export function validIsoDate(value: string | null): string | null {
  if (!value) return null;
  const match = ISO_DATE.exec(value);
  if (!match) return null;
  const [year, month, day] = [Number(match[1]), Number(match[2]), Number(match[3])];
  const date = new Date(Date.UTC(year, month - 1, day));
  const valid = date.getUTCFullYear() === year && date.getUTCMonth() === month - 1 && date.getUTCDate() === day;
  return valid ? value : null;
}

function among(value: string | null, options: { id: string }[] | null): string | null {
  if (!value || !options) return null;
  return options.some((option) => option.id === value) ? value : null;
}

function text(value: string | null, max: number): string | null {
  if (!value) return null;
  const cleaned = value.replace(/\s+/g, " ").trim();
  return cleaned ? cleaned.slice(0, max) : null;
}

/** Aucune valeur de pré-remplissage dans l'URL (formulaire vierge habituel). */
export const PREFILL_KEYS = ["montant", "date", "nature", "tresorerie", "destination", "tiers", "tva", "libelle", "reference"];

export function hasPrefill(params: PrefillParams): boolean {
  return PREFILL_KEYS.some((key) => single(params, key) !== null);
}

/**
 * Valeurs de départ validées. `amount` est rendu au format éditable du formulaire
 * (« 12,50 » pour une devise à décimales) à partir des unités mineures de l'URL.
 */
export function parsePrefill(params: PrefillParams, choices: PrefillChoices, decimals: number): GuidedPrefill {
  const minor = single(params, "montant");
  return {
    entryDate: validIsoDate(single(params, "date")),
    amount: minor && MINOR_UNITS.test(minor) ? amountInputValue(minor, decimals) : null,
    natureId: among(single(params, "nature"), choices.natures),
    treasuryId: among(single(params, "tresorerie"), choices.treasury),
    targetId: among(single(params, "destination"), choices.target),
    partyId: among(single(params, "tiers"), choices.parties),
    vatIncluded: choices.vatAllowed && single(params, "tva") === "1",
    label: text(single(params, "libelle"), 200),
    reference: text(single(params, "reference"), 60),
  };
}

/** Lien vers la saisie guidée pré-remplie par un résultat contrôlé de l'API. */
export function prefillHref(
  base: string,
  result: {
    operation: string;
    entry_date: string | null;
    amount: string | null;
    nature_account_id: string | null;
    treasury_account_id: string | null;
    target_treasury_account_id: string | null;
    party_account_id: string | null;
    vat_included: boolean;
    label: string | null;
    reference: string | null;
  },
): string {
  const query = new URLSearchParams({ operation: result.operation });
  const pairs: [string, string | null][] = [
    ["montant", result.amount],
    ["date", result.entry_date],
    ["nature", result.nature_account_id],
    ["tresorerie", result.treasury_account_id],
    ["destination", result.target_treasury_account_id],
    ["tiers", result.party_account_id],
    ["tva", result.vat_included ? "1" : null],
    ["libelle", result.label],
    ["reference", result.reference],
  ];
  for (const [key, value] of pairs) if (value) query.set(key, value);
  return `${base}?${query.toString()}`;
}
