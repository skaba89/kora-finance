import { describe, expect, it } from "vitest";

import { salesDocNumber } from "./labels";

describe("salesDocNumber", () => {
  it("affiche le numéro complet renvoyé par l'API (même que le PDF)", () => {
    expect(salesDocNumber({ doc_kind: "invoice", number: 42, display_number: "FAC-2026-00042" })).toBe("FAC-2026-00042");
  });

  it("retombe sur le raccourci quand l'API ne le fournit pas", () => {
    expect(salesDocNumber({ doc_kind: "credit_note", number: 3 })).toBe("AV-3");
    expect(salesDocNumber({ doc_kind: "quote", number: 7, display_number: null })).toBe("DEV-7");
  });

  it("n'invente pas de numéro pour un brouillon", () => {
    expect(salesDocNumber({ doc_kind: "invoice", number: null, display_number: null })).toBe("…");
  });
});
