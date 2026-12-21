import { describe, expect, it } from "vitest";

import { lineAccountOptions, parseDocumentLines } from "./document-lines";

function reader(values: Record<string, string>) {
  return (name: string) => values[name] ?? "";
}

describe("parseDocumentLines", () => {
  it("convertit sans flottant : millièmes, unités mineures, points de base", () => {
    const result = parseDocumentLines(
      reader({
        label_1: "Riz 50 kg",
        qty_1: "1,5",
        price_1: "450 000",
        discount_1: "12.5",
        tax_mode_1: "rate",
        tax_rate_1: "tva-18",
      }),
    );
    expect(result).toEqual({
      ok: true,
      lines: [
        {
          label: "Riz 50 kg",
          quantity: 1500,
          unit_price_ht: 450000,
          discount_bp: 1250,
          tax_rate_id: "tva-18",
        },
      ],
    });
  });

  it("ignore les lignes sans désignation et garde les valeurs par défaut", () => {
    const result = parseDocumentLines(reader({ label_2: "Service", qty_2: "2" }));
    expect(result).toEqual({
      ok: true,
      lines: [
        { label: "Service", quantity: 2000, unit_price_ht: 0, discount_bp: 0, tax_exempt_reason: "Exonéré" },
      ],
    });
  });

  it("taux demandé mais absent : motif explicite, jamais un taux inventé", () => {
    const result = parseDocumentLines(reader({ label_1: "A", qty_1: "1", tax_mode_1: "rate" }));
    expect(result.ok && result.lines[0]?.tax_exempt_reason).toBe("Taux manquant : à compléter");
  });

  it.each([
    ["quantité absente", { qty_1: "" }],
    ["quantité nulle", { qty_1: "0" }],
    ["quantité à 4 décimales", { qty_1: "1,0005" }],
    ["quantité négative", { qty_1: "-1" }],
    ["prix décimal (arrondi refusé)", { price_1: "12.7" }],
    ["prix en exposant", { price_1: "1e6" }],
    ["prix au-delà de 2^53", { price_1: "9007199254740993" }],
    ["remise au-delà de 100 %", { discount_1: "100,01" }],
    ["remise à 3 décimales", { discount_1: "1,234" }],
  ])("refuse la ligne au lieu de l'ignorer ou l'arrondir : %s", (_, override) => {
    const result = parseDocumentLines(reader({ label_1: "Ligne", qty_1: "1", price_1: "100", ...override }));
    expect(result).toEqual({ ok: false, slot: 1 });
  });

  it("signale le numéro de la première ligne invalide", () => {
    const result = parseDocumentLines(
      reader({ label_1: "OK", qty_1: "1", label_3: "KO", qty_3: "abc" }),
    );
    expect(result).toEqual({ ok: false, slot: 3 });
  });
});

describe("imputation multi-comptes des lignes", () => {
  it("transmet le compte choisi et l'omet quand la ligne suit le compte par défaut", () => {
    const result = parseDocumentLines(
      reader({ label_1: "Service", qty_1: "1", price_1: "100", account_1: "c706", label_2: "Vente", qty_2: "1" }),
    );
    expect(result.ok && result.lines.map((line) => line.account_id)).toEqual(["c706", undefined]);
  });

  it("ne propose que les comptes actifs de la classe attendue et sans sous-compte", () => {
    const comptes = [
      { id: "a70", number: "70", label: "Ventes", is_active: true },
      { id: "a701", number: "701", label: "Ventes de marchandises", is_active: true },
      { id: "a706", number: "706", label: "Services vendus", is_active: true },
      { id: "a707", number: "707", label: "Produits accessoires", is_active: false },
      { id: "a411", number: "411", label: "Clients", is_active: true },
    ];
    expect(lineAccountOptions(comptes, ["7"])).toEqual([
      { value: "a701", label: "701 — Ventes de marchandises" },
      { value: "a706", label: "706 — Services vendus" },
    ]);
  });
});
