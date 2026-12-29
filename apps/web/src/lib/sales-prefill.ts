/**
 * Pré-remplissage du formulaire de création d'un devis ou d'une facture à partir d'une
 * proposition « facture depuis une phrase » (7H). Seules les valeurs contrôlées par
 * Kora sont reprises ; une valeur absente laisse le champ vide. Aucun nombre flottant :
 * quantités en millièmes converties par chaîne, prix en unités mineures tels quels.
 */

import { DOCUMENT_LINE_SLOTS } from "@/lib/document-lines";

export type SalesPrefillSource = {
  doc_kind: "invoice" | "quote" | null;
  partner_id: string | null;
  due_on: string | null;
  lines: {
    label: string | null;
    quantity: number | null;
    unit_price_ht: string | null;
    tax_rate_id: string | null;
  }[];
};

export type SalesPrefillLine = { label: string; qty: string; price: string; taxRateId: string };

export type SalesPrefill = {
  docKind: string;
  partnerId: string;
  dueOn: string;
  lines: SalesPrefillLine[];
  /** Lignes proposées au-delà des emplacements du formulaire : à ajouter à la main. */
  omitted: number;
};

/** Millièmes → saisie décimale du formulaire (3000 → "3", 2500 → "2.5"). */
export function quantityInput(thousandths: number | null): string {
  if (thousandths === null || !Number.isSafeInteger(thousandths) || thousandths <= 0) return "";
  const digits = String(thousandths).padStart(4, "0");
  const whole = digits.slice(0, -3).replace(/^0+(?=\d)/, "");
  const fraction = digits.slice(-3).replace(/0+$/, "");
  return fraction ? `${whole}.${fraction}` : whole;
}

export function salesPrefill(source: SalesPrefillSource, partnerIds: readonly string[]): SalesPrefill {
  const slots = DOCUMENT_LINE_SLOTS.length;
  return {
    docKind: source.doc_kind ?? "",
    // Un client désactivé depuis la proposition n'est plus dans la liste : à choisir.
    partnerId: source.partner_id && partnerIds.includes(source.partner_id) ? source.partner_id : "",
    dueOn: source.due_on ?? "",
    lines: source.lines.slice(0, slots).map((line) => ({
      label: line.label ?? "",
      qty: quantityInput(line.quantity),
      price: line.unit_price_ht && /^\d+$/.test(line.unit_price_ht) ? line.unit_price_ht : "",
      taxRateId: line.tax_rate_id ?? "",
    })),
    omitted: Math.max(0, source.lines.length - slots),
  };
}
