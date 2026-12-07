import { describe, expect, it } from "vitest";

import { parseMonthlyWeights } from "./budget-phasing";

describe("poids mensuels (V07e)", () => {
  it("accepte un entier par mois, au moins un non nul", () => {
    expect(parseMonthlyWeights(["3", " 0 ", "1"], 3)).toEqual([3, 0, 1]);
    expect(parseMonthlyWeights(["1000000"], 1)).toEqual([1_000_000]);
  });

  it("refuse les saisies invalides", () => {
    expect(parseMonthlyWeights(["0", "0"], 2)).toBeNull();
    expect(parseMonthlyWeights(["1"], 2)).toBeNull();
    expect(parseMonthlyWeights(["1", ""], 2)).toBeNull();
    expect(parseMonthlyWeights(["1,5", "1"], 2)).toBeNull();
    expect(parseMonthlyWeights(["-1", "2"], 2)).toBeNull();
    expect(parseMonthlyWeights(["1000001"], 1)).toBeNull();
    expect(parseMonthlyWeights([], 0)).toBeNull();
  });
});
