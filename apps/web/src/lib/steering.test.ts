import { describe, expect, it } from "vitest";

import { steeringItems } from "./steering";

const base = "/dossiers/x";

describe("synthèse de pilotage (L13)", () => {
  it("n'affiche que les indicateurs dont la source est disponible", () => {
    expect(steeringItems({ base, english: false, budgets: null, analytics: null, assets: null })).toEqual([]);
    const items = steeringItems({ base, english: false, budgets: [], analytics: null, assets: null });
    expect(items.map(i => [i.id, i.tone, i.message])).toEqual([["budgets", "neutral", "Aucun budget pour cet exercice."]]);
  });

  it("le dépassement prime sur le rythme élevé, puis l'avance sur le conforme", () => {
    const danger = steeringItems({ base, english: false, budgets: [{ pace: "exceeded" }, { pace: "ahead" }, { pace: "on_track" }], analytics: null, assets: null })[0];
    expect(danger).toMatchObject({ tone: "danger", value: "1 / 3", message: "1 dépassé(s), 1 à rythme élevé.", href: `${base}/budgets` });
    const warning = steeringItems({ base, english: true, budgets: [{ pace: "ahead" }, { pace: "on_track" }], analytics: null, assets: null })[0];
    expect(warning).toMatchObject({ tone: "warning", value: "1 / 2", message: "1 budget(s) used faster than planned." });
    expect(steeringItems({ base, english: false, budgets: [{ pace: "on_track" }], analytics: null, assets: null })[0]?.tone).toBe("ok");
  });

  it("analytique : lignes à ventiler, lien filtré ; immobilisations : base formatée", () => {
    const [analytique, immobilisations] = steeringItems({
      base,
      english: false,
      budgets: null,
      analytics: { pending: 3, total: 10 },
      assets: { count: 2, depreciableBase: "34 999 999 GNF" },
    });
    expect(analytique).toMatchObject({ tone: "warning", value: "7 / 10", href: `${base}/analytique?filtre=a-ventiler` });
    expect(immobilisations).toMatchObject({ value: "2", message: "Base amortissable : 34 999 999 GNF." });
    expect(steeringItems({ base, english: false, budgets: null, analytics: { pending: 0, total: 4 }, assets: null })[0]?.tone).toBe("ok");
  });
});
