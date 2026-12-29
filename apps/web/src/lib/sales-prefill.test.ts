import { describe, expect, it } from "vitest";

import { quantityInput, salesPrefill } from "./sales-prefill";

const PARTNER = "8d0f6c1e-3a4b-4c5d-8e9f-0a1b2c3d4e5f";
const RATE = "1b2c3d4e-5f60-4718-8293-a4b5c6d7e8f9";

describe("quantityInput", () => {
  it("convertit les millièmes sans nombre flottant", () => {
    expect(quantityInput(3000)).toBe("3");
    expect(quantityInput(2500)).toBe("2.5");
    expect(quantityInput(1)).toBe("0.001");
    expect(quantityInput(12345)).toBe("12.345");
  });

  it("laisse vide une quantité absente ou invalide", () => {
    expect(quantityInput(null)).toBe("");
    expect(quantityInput(0)).toBe("");
    expect(quantityInput(-1000)).toBe("");
    expect(quantityInput(1.5)).toBe("");
  });
});

describe("salesPrefill", () => {
  const line = { label: "Sacs de riz", quantity: 3000, unit_price_ht: "450000", tax_rate_id: RATE };

  it("reprend les valeurs contrôlées", () => {
    const prefill = salesPrefill(
      { doc_kind: "invoice", partner_id: PARTNER, due_on: "2027-01-15", lines: [line] },
      [PARTNER],
    );
    expect(prefill).toEqual({
      docKind: "invoice",
      partnerId: PARTNER,
      dueOn: "2027-01-15",
      lines: [{ label: "Sacs de riz", qty: "3", price: "450000", taxRateId: RATE }],
      omitted: 0,
    });
  });

  it("laisse vides les valeurs à compléter", () => {
    const prefill = salesPrefill(
      {
        doc_kind: null,
        partner_id: null,
        due_on: null,
        lines: [{ label: null, quantity: null, unit_price_ht: null, tax_rate_id: null }],
      },
      [PARTNER],
    );
    expect(prefill.docKind).toBe("");
    expect(prefill.partnerId).toBe("");
    expect(prefill.lines).toEqual([{ label: "", qty: "", price: "", taxRateId: "" }]);
  });

  it("ignore un client qui n'est plus proposé et compte les lignes en trop", () => {
    const prefill = salesPrefill(
      { doc_kind: "quote", partner_id: PARTNER, due_on: null, lines: [line, line, line, line, line] },
      [],
    );
    expect(prefill.partnerId).toBe("");
    expect(prefill.lines).toHaveLength(3);
    expect(prefill.omitted).toBe(2);
  });

  it("refuse un prix qui n'est pas une chaîne de chiffres", () => {
    const prefill = salesPrefill(
      { doc_kind: "invoice", partner_id: PARTNER, due_on: null, lines: [{ ...line, unit_price_ht: "4.5" }] },
      [PARTNER],
    );
    expect(prefill.lines[0]?.price).toBe("");
  });
});
