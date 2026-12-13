import { describe, expect, it } from "vitest";

import { amountInputValue, integerAmountInput, parseAmount, safeIntegerAmount, sumAmounts } from "./amounts";

describe("parseAmount", () => {
  it("lit un montant GNF avec ou sans séparateurs", () => {
    expect(parseAmount("1 500 000", 0)).toBe("1500000");
    expect(parseAmount("1 500 000", 0)).toBe("1500000");
    expect(parseAmount("007", 0)).toBe("7");
    expect(parseAmount("", 0)).toBe("0");
  });

  it("refuse les décimales en GNF et toute saisie non numérique", () => {
    expect(parseAmount("12,5", 0)).toBeNull();
    expect(parseAmount("-100", 0)).toBeNull();
    expect(parseAmount("1e6", 0)).toBeNull();
    expect(parseAmount("abc", 0)).toBeNull();
  });

  it("gère les devises à décimales sans flottant", () => {
    expect(parseAmount("12,5", 2)).toBe("1250");
    expect(parseAmount("0.07", 2)).toBe("7");
    expect(parseAmount("12,345", 2)).toBeNull();
  });

  it("refuse les montants démesurés", () => {
    expect(parseAmount("9".repeat(19), 0)).toBeNull();
  });
});

describe("amountInputValue", () => {
  it("restitue la saisie", () => {
    expect(amountInputValue("1500000", 0)).toBe("1500000");
    expect(amountInputValue("0", 0)).toBe("");
    expect(amountInputValue("7", 2)).toBe("0,07");
  });
});

describe("sumAmounts", () => {
  it("additionne au-delà de la précision des nombres JavaScript", () => {
    expect(sumAmounts(["9007199254740993", "1"])).toBe(9007199254740994n);
  });
});

describe("safeIntegerAmount", () => {
  it("restitue exactement un montant jusqu'à Number.MAX_SAFE_INTEGER", () => {
    expect(safeIntegerAmount("0")).toBe(0);
    expect(safeIntegerAmount("1500000")).toBe(1_500_000);
    expect(safeIntegerAmount("9007199254740991")).toBe(Number.MAX_SAFE_INTEGER);
  });

  it("refuse un montant que Number() arrondirait silencieusement", () => {
    // Number("9007199254740993") === 9007199254740992 : un GNF disparaîtrait.
    expect(Number("9007199254740993")).toBe(9007199254740992);
    expect(safeIntegerAmount("9007199254740992")).toBeNull();
    expect(safeIntegerAmount("9007199254740993")).toBeNull();
    expect(safeIntegerAmount("100000000000000000")).toBeNull();
  });

  it("refuse toute forme non canonique (décimale, exposant, signe, zéros initiaux)", () => {
    for (const raw of ["", "12.5", "1e3", "-1", "+1", "007", " 1", "0x10"]) {
      expect(safeIntegerAmount(raw)).toBeNull();
    }
  });
});

describe("integerAmountInput", () => {
  it("accepte un entier en unités mineures, espaces de milliers compris", () => {
    expect(integerAmountInput("150000")).toBe(150_000);
    expect(integerAmountInput("1 500 000")).toBe(1_500_000);
  });

  it("refuse au lieu d'arrondir (NaN, refusé par la validation des actions)", () => {
    for (const raw of ["", "  ", "12.7", "12,7", "1e6", "-5", "abc", "9007199254740993"]) {
      expect(Number.isNaN(integerAmountInput(raw))).toBe(true);
    }
  });
});
