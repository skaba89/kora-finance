import { describe, expect, it } from "vitest";

import { purchasesDisplayNumber } from "./labels";

describe("purchasesDisplayNumber", () => {
  it("affiche le numéro complet renvoyé par l'API", () => {
    expect(purchasesDisplayNumber("supplier_invoice", 42, "FACH-2026-00042")).toBe("FACH-2026-00042");
  });

  it("retombe sur le raccourci sans numéro complet", () => {
    expect(purchasesDisplayNumber("supplier_credit_note", 3)).toBe("AVF-3");
    expect(purchasesDisplayNumber("supplier_invoice", 7, null)).toBe("FACH-7");
  });

  it("affiche un tiret pour un brouillon", () => {
    expect(purchasesDisplayNumber("supplier_invoice", null, null)).toBe("—");
  });
});
