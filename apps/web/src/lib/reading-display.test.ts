import { describe, expect, it } from "vitest";

import { formatConfidence, readingSuggestionsView } from "./reading-display";

const compact = (s: string) => s.replace(/\s/g, " ");

describe("readingSuggestionsView", () => {
  it("formate montants GNF et dates selon la langue, sans flottant", () => {
    const view = readingSuggestionsView(
      { dates: ["2026-11-12"], amounts: ["1416000", "9007199254740993"], accounts: ["443", "445"] },
      "fr",
    );
    expect(view.dates).toEqual(["12/11/2026"]);
    expect(view.amounts.map(compact)).toEqual(["1 416 000 GNF", "9 007 199 254 740 993 GNF"]);
    expect(view.accounts).toEqual(["443", "445"]);
  });

  it("anglais : date jour/mois/année britannique", () => {
    expect(readingSuggestionsView({ dates: ["2026-11-12"] }, "en").dates).toEqual(["12/11/2026"]);
  });

  it("ignore les valeurs mal formées au lieu de faire échouer la page", () => {
    const view = readingSuggestionsView(
      { dates: ["12/11/2026", ""], amounts: ["12.5", "-3", "abc"], accounts: ["44x"] },
      "fr",
    );
    expect(view).toEqual({ dates: [], amounts: [], accounts: [] });
  });

  it("sans suggestions : listes vides", () => {
    expect(readingSuggestionsView(null, "fr")).toEqual({ dates: [], amounts: [], accounts: [] });
  });
});

describe("formatConfidence", () => {
  it("typographie française et anglaise", () => {
    expect(formatConfidence(94, "fr")).toBe("94 %");
    expect(formatConfidence(94, "en")).toBe("94%");
  });
});
