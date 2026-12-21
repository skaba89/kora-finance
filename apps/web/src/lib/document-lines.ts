/**
 * Lignes saisies dans les formulaires de création de devis, factures et avoirs (ventes
 * et achats). Conversion SANS nombre flottant : quantité en millièmes, prix en unités
 * mineures entières, remise en points de base. Une ligne nommée mais mal renseignée est
 * REFUSÉE (numéro de ligne renvoyé) : elle n'est jamais ignorée ni arrondie en silence.
 */

import { parseAmount, safeIntegerAmount } from "@/lib/amounts";

export const DOCUMENT_LINE_SLOTS = [1, 2, 3] as const;

export type DocumentLineBody = {
  label: string;
  /** Millièmes d'unité : 1,5 unité = 1500. */
  quantity: number;
  /** Unités mineures de la devise du dossier. */
  unit_price_ht: number;
  /** Points de base : 12,5 % = 1250. */
  discount_bp: number;
  tax_rate_id?: string;
  tax_exempt_reason?: string;
  /** Compte d'imputation propre à la ligne ; absent = compte par défaut à la comptabilisation. */
  account_id?: string;
};

export type DocumentLinesResult =
  | { ok: true; lines: DocumentLineBody[] }
  | { ok: false; slot: number };

/** Entier exact (≤ 2^53 − 1) d'une saisie décimale à `decimals` chiffres au plus, ou null. */
function exactInteger(raw: string, decimals: number): number | null {
  const minor = parseAmount(raw, decimals);
  return minor === null ? null : safeIntegerAmount(minor);
}

/**
 * Lit les lignes 1 à 3. `read` renvoie la valeur brute d'un champ ("" si absent).
 * Une ligne sans désignation est vide et ignorée ; une ligne avec désignation exige une
 * quantité > 0 (3 décimales au plus), un prix entier ≥ 0 (vide = 0) et une remise entre
 * 0 et 100 % (2 décimales au plus). Virgule ou point acceptés ; exposant, signe et
 * valeur au-delà de 2^53 refusés.
 */
export function parseDocumentLines(read: (name: string) => string): DocumentLinesResult {
  const lines: DocumentLineBody[] = [];
  for (const slot of DOCUMENT_LINE_SLOTS) {
    const label = read(`label_${slot}`).trim();
    if (!label) continue;
    const quantity = exactInteger(read(`qty_${slot}`), 3);
    const price = exactInteger(read(`price_${slot}`), 0);
    const discount = exactInteger(read(`discount_${slot}`), 2);
    if (quantity === null || quantity <= 0 || price === null || discount === null || discount > 10000) {
      return { ok: false, slot };
    }
    const line: DocumentLineBody = { label, quantity, unit_price_ht: price, discount_bp: discount };
    if (read(`tax_mode_${slot}`) === "rate") {
      const rate = read(`tax_rate_${slot}`);
      if (rate) line.tax_rate_id = rate;
      else line.tax_exempt_reason = "Taux manquant : à compléter";
    } else {
      line.tax_exempt_reason = read(`tax_reason_${slot}`) || "Exonéré";
    }
    const account = read(`account_${slot}`);
    if (account) line.account_id = account;
    lines.push(line);
  }
  return { ok: true, lines };
}

export type AccountChoice = { id: string; number: string; label: string; is_active: boolean };

/**
 * Comptes proposés pour l'imputation d'une ligne : actifs, de la classe attendue
 * (« 7 » pour une vente ; « 6 » ou « 2 » pour un achat) et sans sous-compte — l'API
 * applique la même règle et refuse tout autre compte.
 */
export function lineAccountOptions(
  accounts: readonly AccountChoice[],
  classes: readonly string[],
): { value: string; label: string }[] {
  const numbers = accounts.map((account) => account.number);
  return accounts
    .filter((account) => account.is_active && classes.some((c) => account.number.startsWith(c)))
    .filter((account) => !numbers.some((n) => n.length > account.number.length && n.startsWith(account.number)))
    .sort((a, b) => a.number.localeCompare(b.number))
    .map((account) => ({ value: account.id, label: `${account.number} — ${account.label}` }));
}
