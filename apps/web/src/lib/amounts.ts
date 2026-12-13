/**
 * Saisie et calcul de montants sans nombre flottant : les montants sont des chaînes de
 * chiffres en unités mineures (comme dans l'API) et les sommes se font en BigInt.
 */

/**
 * Convertit une saisie (« 1 500 000 », « 1500000 », « 12,50 » pour une devise à
 * décimales) en unités mineures. Renvoie null si la saisie est invalide, "0" si vide.
 */
export function parseAmount(input: string, decimals: number): string | null {
  const compact = input.replace(/[\s  ]/g, "");
  if (compact === "") return "0";
  const pattern = decimals > 0 ? new RegExp(`^(\\d+)(?:[.,](\\d{1,${decimals}}))?$`) : /^(\d+)$/;
  const match = pattern.exec(compact);
  if (!match) return null;
  const whole = (match[1] ?? "0").replace(/^0+(?=\d)/, "");
  const fraction = (match[2] ?? "").padEnd(decimals, "0");
  const minor = `${whole}${fraction}`.replace(/^0+(?=\d)/, "");
  return minor.length > 18 ? null : minor;
}

/** Valeur éditable (sans séparateurs de milliers) d'un montant en unités mineures. */
export function amountInputValue(minor: string, decimals: number): string {
  if (minor === "0") return "";
  if (decimals === 0) return minor;
  const padded = minor.padStart(decimals + 1, "0");
  return `${padded.slice(0, -decimals)},${padded.slice(-decimals)}`;
}

export function sumAmounts(values: readonly string[]): bigint {
  return values.reduce((total, value) => total + BigInt(value), 0n);
}

/**
 * Entier JavaScript exact d'un montant en unités mineures, ou null s'il dépasse
 * Number.MAX_SAFE_INTEGER (2^53 − 1). Au-delà, Number() arrondit silencieusement
 * (9007199254740993 devient 9007199254740992) : on refuse plutôt que de transmettre
 * un montant faux. Réservé aux contrats d'API qui typent encore le montant en entier.
 */
export function safeIntegerAmount(minor: string): number | null {
  if (!/^(0|[1-9]\d*)$/.test(minor)) return null;
  if (BigInt(minor) > BigInt(Number.MAX_SAFE_INTEGER)) return null;
  return Number(minor);
}

/**
 * Montant saisi dans un formulaire dont l'API attend un entier en unités mineures :
 * chiffres seuls (espaces de milliers tolérés), sans décimale, exposant ni signe, et
 * au plus Number.MAX_SAFE_INTEGER. NaN sinon, pour que la validation existante
 * (`!Number.isFinite(x) || x <= 0`) refuse la saisie au lieu de l'arrondir.
 */
export function integerAmountInput(raw: string): number {
  const minor = raw.trim() === "" ? null : parseAmount(raw, 0);
  return (minor === null ? null : safeIntegerAmount(minor)) ?? Number.NaN;
}
