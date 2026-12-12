import { describe, expect, it } from "vitest";

import { CHECKS, CONTRACT_KINDS, ITEM_KINDS, PROPOSAL_LINES, RUN_STATUSES, WARNINGS, label, monthLabel, monthOptions, options } from "./payroll";

describe("libellés de la paie simulée (P17)", () => {
  it("chaque code a un libellé français et anglais non vide", () => {
    for (const labels of [CHECKS, CONTRACT_KINDS, ITEM_KINDS, PROPOSAL_LINES, RUN_STATUSES, WARNINGS]) {
      for (const pair of Object.values(labels)) {
        expect(pair).toHaveLength(2);
        expect(pair.every(text => text.trim().length > 0)).toBe(true);
      }
    }
  });

  it("choisit la langue demandée", () => {
    expect(label(RUN_STATUSES, "FINALIZED", "fr")).toBe("Arrêté");
    expect(label(RUN_STATUSES, "FINALIZED", "en")).toBe("Finalised");
    expect(options(ITEM_KINDS, "en")[0]).toEqual({ value: "PRIME", label: "Bonus" });
  });

  it("les éléments variables sont signalés à valider dans les deux langues", () => {
    expect(WARNINGS.ITEMS_TO_VALIDATE[0]).toContain("expert-comptable guinéen");
    expect(WARNINGS.ITEMS_TO_VALIDATE[1]).toContain("Guinean chartered accountant");
  });
});

describe("mois de paie", () => {
  it("n'a pas de décalage de fuseau au premier jour du mois", () => {
    expect(monthLabel("2026-03-01", "fr")).toBe("mars 2026");
    expect(monthLabel("2026-01-01", "en")).toBe("January 2026");
  });

  it("propose douze mois numérotés", () => {
    const months = monthOptions("fr");
    expect(months).toHaveLength(12);
    expect(months[0]).toEqual({ value: "1", label: "janvier" });
    expect(months[11]).toEqual({ value: "12", label: "décembre" });
  });
});
