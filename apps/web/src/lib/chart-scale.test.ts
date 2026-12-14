import { describe, expect, it } from "vitest";

import { compactAmount, niceStep, valueAxis, yPosition } from "./chart-scale";

const nb = (s: string) => s.replace(/\s/g, " ");

describe("niceStep", () => {
  it("choisit un pas rond 1, 2 ou 5 × 10^n", () => {
    expect(niceStep(155_230_000n, 4)).toBe(50_000_000n);
    expect(niceStep(100n, 4)).toBe(50n);
    expect(niceStep(7n, 4)).toBe(2n);
    expect(niceStep(0n, 4)).toBe(1n);
  });
});

describe("valueAxis", () => {
  it("inclut zéro et borne aux graduations", () => {
    expect(valueAxis([155_230_000n, 119_745_000n])).toEqual({
      lo: 0n,
      hi: 200_000_000n,
      ticks: [0n, 50_000_000n, 100_000_000n, 150_000_000n, 200_000_000n],
    });
  });

  it("solde négatif : l'axe descend sous zéro avec un pas rond", () => {
    const axis = valueAxis([-9_495_000n, 35_345_000n]);
    expect(axis.lo).toBe(-20_000_000n);
    expect(axis.hi).toBe(40_000_000n);
    expect(axis.ticks).toContain(0n);
  });

  it("exact au-delà de 2^53", () => {
    const axis = valueAxis([9_007_199_254_740_993n]);
    expect(axis.hi >= 9_007_199_254_740_993n).toBe(true);
    expect(axis.ticks.at(-1)).toBe(axis.hi);
  });

  it("sans données : axe neutre", () => {
    expect(valueAxis([])).toEqual({ lo: 0n, hi: 1n, ticks: [0n] });
    expect(valueAxis([0n, 0n])).toEqual({ lo: 0n, hi: 1n, ticks: [0n] });
  });
});

describe("yPosition", () => {
  it("0 en haut de l'axe, hauteur en bas", () => {
    const axis = { lo: -100n, hi: 100n, ticks: [] };
    expect(yPosition(100n, axis, 200)).toBe(0);
    expect(yPosition(0n, axis, 200)).toBe(100);
    expect(yPosition(-100n, axis, 200)).toBe(200);
  });
});

describe("compactAmount", () => {
  it("abrège en français, tronqué au dixième", () => {
    expect(nb(compactAmount(150_000_000n, "GNF", "fr"))).toBe("150 M");
    expect(nb(compactAmount(1_590_000_000n, "GNF", "fr"))).toBe("1,5 Md");
    expect(nb(compactAmount(-9_495_000n, "GNF", "fr"))).toBe("-9,4 M");
    expect(nb(compactAmount(25_000n, "GNF", "fr"))).toBe("25 k");
    expect(compactAmount(0n, "GNF", "fr")).toBe("0");
  });

  it("anglais et devise à décimales (unités majeures)", () => {
    expect(compactAmount(1_500_000_000n, "GNF", "en")).toBe("1.5bn");
    expect(nb(compactAmount(250_000_00n, "EUR", "fr"))).toBe("250 k");
  });
});
