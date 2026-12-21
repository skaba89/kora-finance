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

  describe("L08 : engagements des bons de commande", () => {
    const format = (amount: bigint) => `${amount} GNF`;
    const row = (level: "ok" | "alert" | "exceeded", committed: string, pending = "0") => ({ level, committed, pending });
    const engagements = (items: ReturnType<typeof row>[], english = false, budgetAlertBp = 8000) =>
      steeringItems({ base, english, budgets: null, commitments: { items, budgetAlertBp, format }, analytics: null, assets: null });

    it("absent sans droit sur les achats ou sans aucun bon engagé ni soumis", () => {
      expect(steeringItems({ base, english: false, budgets: null, commitments: null, analytics: null, assets: null })).toEqual([]);
      expect(engagements([row("ok", "0"), row("alert", "0")])).toEqual([]);
    });

    it("dépassement, puis seuil d'alerte, puis conforme ; lien vers les budgets d'achats", () => {
      const [danger] = engagements([row("exceeded", "500"), row("alert", "100"), row("ok", "0", "40")]);
      expect(danger).toMatchObject({
        id: "engagements",
        tone: "danger",
        value: "1 / 3",
        message: "1 budget(s) dépassé(s) en comptant les engagements. 1 au-delà du seuil d'alerte. Engagé non comptabilisé : 600 GNF ; en attente d'approbation : 40 GNF.",
        href: `${base}/achats/budgets`,
      });
      const [warning] = engagements([row("alert", "10"), row("ok", "0")], false, 8250);
      expect(warning).toMatchObject({ tone: "warning", value: "1 / 2" });
      expect(warning?.message).toContain("1 budget(s) au-delà du seuil d'alerte (82,5 %).");
      const [ok] = engagements([row("ok", "0", "7")], true);
      expect(ok).toMatchObject({ tone: "ok", value: "1 / 1" });
      expect(ok?.message).toBe("No budget beyond the alert threshold (80%). Committed, not yet posted: 0 GNF; awaiting approval: 7 GNF.");
    });

    it("somme en BigInt au-delà de 2^53", () => {
      const [item] = engagements([row("ok", "9007199254740993"), row("ok", "1")]);
      expect(item?.message).toContain("Engagé non comptabilisé : 9007199254740994 GNF");
    });

    it("placé juste après l'indicateur des budgets", () => {
      const items = steeringItems({
        base,
        english: false,
        budgets: [{ pace: "on_track" }],
        commitments: { items: [row("ok", "1")], budgetAlertBp: 8000, format },
        analytics: { pending: 0, total: 1 },
        assets: null,
      });
      expect(items.map(item => item.id)).toEqual(["budgets", "engagements", "analytique"]);
    });
  });

  describe("F05 : recouvrement clients (B-4)", () => {
    const format = (amount: bigint) => `${amount} GNF`;
    const data = (outstanding: string, overdue: string, overdueShareBp: number, billed = "100") =>
      ({ dsoDays: 42, lookbackDays: 90, outstanding, overdue, overdueShareBp, billed, format });
    const recouvrement = (collections: ReturnType<typeof data> | null, english = false) =>
      steeringItems({ base, english, budgets: null, collections, analytics: null, assets: null });

    it("absent sans droit sur les ventes, ou sans encours ni facturation", () => {
      expect(recouvrement(null)).toEqual([]);
      expect(recouvrement(data("0", "0", 0, "0"))).toEqual([]);
    });

    it("encours échu : avertissement, part échue et DSO ; lien vers le recouvrement", () => {
      const [item] = recouvrement(data("1000", "250", 2500));
      expect(item).toMatchObject({
        id: "recouvrement",
        tone: "warning",
        value: "42 j",
        message: "Encours : 1000 GNF, dont 250 GNF échu (25 %). DSO mesuré sur 90 jours.",
        href: `${base}/ventes?vue=recouvrement`,
      });
      const [english] = recouvrement(data("1000", "333", 3330), true);
      expect(english).toMatchObject({ value: "42 d", message: "Outstanding: 1000 GNF, of which 333 GNF overdue (33.3%). DSO measured over 90 days." });
      expect(recouvrement(data("1000", "333", 3330))[0]?.message).toContain("(33,3 %)");
    });

    it("sans facture échue : conforme, même sans encours si la fenêtre a été facturée", () => {
      expect(recouvrement(data("500", "0", 0))[0]).toMatchObject({ tone: "ok", message: "Encours : 500 GNF, aucune facture échue. DSO mesuré sur 90 jours." });
      expect(recouvrement(data("0", "0", 0, "10"))[0]?.tone).toBe("ok");
    });

    it("placé après les engagements et avant l'analytique", () => {
      const items = steeringItems({
        base,
        english: false,
        budgets: [{ pace: "on_track" }],
        collections: data("1", "0", 0),
        analytics: { pending: 0, total: 1 },
        assets: null,
      });
      expect(items.map(item => item.id)).toEqual(["budgets", "recouvrement", "analytique"]);
    });
  });

  describe("F05b : dettes fournisseurs (DPO)", () => {
    const format = (amount: bigint) => `${amount} GNF`;
    const data = (outstanding: string, overdue: string, overdueShareBp: number, purchased = "100") =>
      ({ dpoDays: 35, lookbackDays: 90, outstanding, overdue, overdueShareBp, purchased, format });
    const fournisseurs = (payables: ReturnType<typeof data> | null, english = false) =>
      steeringItems({ base, english, budgets: null, payables, analytics: null, assets: null });

    it("absent sans droit sur les achats, ou sans dette ni achat", () => {
      expect(fournisseurs(null)).toEqual([]);
      expect(fournisseurs(data("0", "0", 0, "0"))).toEqual([]);
    });

    it("dette échue : avertissement, part échue et DPO ; lien vers l'échéancier", () => {
      const [item] = fournisseurs(data("1000", "250", 2500));
      expect(item).toMatchObject({
        id: "fournisseurs",
        tone: "warning",
        value: "35 j",
        message: "Dettes fournisseurs : 1000 GNF, dont 250 GNF échu (25 %). DPO mesuré sur 90 jours.",
        href: `${base}/achats#echeancier`,
      });
      const [english] = fournisseurs(data("1000", "333", 3330), true);
      expect(english).toMatchObject({ value: "35 d", message: "Supplier payables: 1000 GNF, of which 333 GNF overdue (33.3%). DPO measured over 90 days." });
    });

    it("montant au-delà de 2^53 conservé exactement (chaînes, BigInt)", () => {
      const [item] = fournisseurs(data("90071992547409930", "0", 0));
      expect(item).toMatchObject({ tone: "ok", message: "Dettes fournisseurs : 90071992547409930 GNF, aucune facture échue. DPO mesuré sur 90 jours." });
    });

    it("placé après le recouvrement et avant l'analytique", () => {
      const items = steeringItems({
        base,
        english: false,
        budgets: null,
        collections: { dsoDays: 1, lookbackDays: 90, outstanding: "1", overdue: "0", overdueShareBp: 0, billed: "1", format },
        payables: data("1", "0", 0),
        analytics: { pending: 0, total: 1 },
        assets: null,
      });
      expect(items.map(item => item.id)).toEqual(["recouvrement", "fournisseurs", "analytique"]);
    });
  });

  describe("marge commerciale et BFR (F05d)", () => {
    const format = (amount: bigint) => `${amount} GNF`;
    const data = (salesOfGoods: string, commercialMargin: string, currentAssets: string, currentLiabilities: string, complete = true) => ({
      salesOfGoods,
      commercialMargin,
      currentAssets,
      currentLiabilities,
      workingCapitalNeed: String(BigInt(currentAssets) - BigInt(currentLiabilities)),
      complete,
      format,
    });
    const pilotage = (indicators: ReturnType<typeof data> | null, english = false) =>
      steeringItems({ base, english, budgets: null, indicators, analytics: null, assets: null });

    it("absents sans droit sur les écritures, ou sans vente ni poste circulant", () => {
      expect(pilotage(null)).toEqual([]);
      expect(pilotage(data("0", "0", "0", "0"))).toEqual([]);
    });

    it("marge en part des ventes de marchandises, BFR positif ; lien vers les états", () => {
      const [marge, bfr] = pilotage(data("1000000", "400000", "1288000", "888000"));
      expect(marge).toMatchObject({
        id: "marge",
        tone: "ok",
        value: "40,0 %",
        message: "Marge commerciale : 400000 GNF sur 1000000 GNF de ventes de marchandises (poste XA).",
        href: `${base}/etats-financiers`,
      });
      expect(bfr).toMatchObject({
        id: "bfr",
        tone: "neutral",
        value: "400000 GNF",
        message: "Besoin de financement du cycle : actif circulant 1288000 GNF, passif circulant 888000 GNF.",
      });
      const [english] = pilotage(data("3", "1", "0", "0"), true);
      expect(english).toMatchObject({ value: "33.3 %", message: "Commercial margin: 1 GNF on 3 GNF of goods sold (line XA)." });
    });

    it("marge négative en avertissement, ressource en fonds de roulement", () => {
      const [marge, bfr] = pilotage(data("1000", "-125", "100", "300"));
      expect(marge).toMatchObject({ tone: "warning", value: "-12,5 %" });
      expect(bfr).toMatchObject({ value: "-200 GNF", message: "Ressource en fonds de roulement : le passif circulant (300 GNF) dépasse l'actif circulant (100 GNF)." });
    });

    it("sans ventes de marchandises : montant de marge ; comptes non affectés signalés", () => {
      const [marge, bfr] = pilotage(data("0", "-50", "10", "0", false));
      expect(marge).toMatchObject({ tone: "warning", value: "-50 GNF" });
      expect(marge?.message).toContain("Des comptes ne sont affectés à aucun poste");
      expect(bfr).toMatchObject({ tone: "warning", value: "10 GNF" });
    });

    it("montants au-delà de 2^53 conservés exactement (chaînes, BigInt)", () => {
      const [bfr] = pilotage(data("0", "0", "90071992547409930", "1"));
      expect(bfr?.value).toBe("90071992547409929 GNF");
    });
  });
});
