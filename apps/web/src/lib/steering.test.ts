import { describe, expect, it } from "vitest";

import { overMonthlyBudget, steeringItems } from "./steering";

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

  it("L13b : comptes au-dessus du budget du mois, en BigInt, mois hors exercice ignoré", () => {
    const monthly = {
      months: ["2026-11", "2026-12"],
      rows: [
        { months: [{ month: "2026-11", actual: "5", budget: "10" }, { month: "2026-12", actual: "9007199254740993", budget: "9007199254740992" }] },
        { months: [{ month: "2026-11", actual: "11", budget: "10" }, { month: "2026-12", actual: "10", budget: "10" }] },
      ],
    };
    expect(overMonthlyBudget(monthly, "2026-12")).toBe(1);
    expect(overMonthlyBudget(monthly, "2026-11")).toBe(1);
    expect(overMonthlyBudget(monthly, "2027-01")).toBeNull();
    expect(overMonthlyBudget(null, "2026-12")).toBeNull();
    expect(overMonthlyBudget({ months: ["2026-12"], rows: [] }, "2026-12")).toBe(0);
  });

  it("L13b : l'alerte du mois relève un budget conforme en avertissement et complète les autres", () => {
    const ok = steeringItems({ base, english: false, budgets: [{ pace: "on_track" }], overMonth: 1, analytics: null, assets: null })[0];
    expect(ok).toMatchObject({ tone: "warning", message: "1 compte(s) au-dessus du budget du mois." });
    const danger = steeringItems({ base, english: true, budgets: [{ pace: "exceeded" }], overMonth: 2, analytics: null, assets: null })[0];
    expect(danger).toMatchObject({ tone: "danger", message: "1 budget(s) exceeded. 2 account(s) above this month's budget." });
    for (const overMonth of [0, null]) {
      expect(steeringItems({ base, english: false, budgets: [{ pace: "on_track" }], overMonth, analytics: null, assets: null })[0]?.tone).toBe("ok");
    }
    expect(steeringItems({ base, english: false, budgets: [], overMonth: 3, analytics: null, assets: null })[0]?.tone).toBe("neutral");
  });
});
