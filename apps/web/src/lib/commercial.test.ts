import { describe, expect, it } from "vitest";

import { offerLabel, offerValue, parseOfferValue, scopeActionLabel, scopeEventDetail } from "./commercial";

const fr = (french: string) => french;
const en = (_: string, english: string) => english;

describe("valeur d'option d'une offre", () => {
  it("fait l'aller-retour, même si le code contient « : »", () => {
    for (const offer of [{ code: "cabinet", version: 3 }, { code: "pme:2026", version: 12 }]) {
      expect(parseOfferValue(offerValue(offer))).toEqual(offer);
    }
  });
  it("refuse une valeur vide ou une version nulle", () => {
    for (const value of ["", "cabinet", "0:cabinet", "1:", "x:cabinet"]) expect(parseOfferValue(value)).toBeNull();
  });
});

describe("libellés", () => {
  it("distingue un plafond nul d'un plafond illimité", () => {
    const label = offerLabel({ code: "essai", version: 1, modules: ["accounting"], active_dossiers: 0, collaborators: null }, fr);
    expect(label).toContain("dossiers : 0");
    expect(label).toContain("collaborateurs : illimité");
  });
  it("traduit les actions et garde visible une action inconnue", () => {
    expect(scopeActionLabel("quota_refused", en)).toBe("Refused: limit reached");
    expect(scopeActionLabel("nouvelle_action", fr)).toBe("nouvelle_action");
  });
  it("détaille un changement d'offre et un dépassement, sinon rien", () => {
    expect(scopeEventDetail({
      previous_offer_code: "a", previous_offer_version: 1, offer_code: "b", offer_version: 2, used: 3, limit: 1,
    }, fr)).toBe("a v1 → b v2 ; consommation : 3 / 1");
    expect(scopeEventDetail({ origin: "creation" }, fr)).toBeNull();
  });
});
