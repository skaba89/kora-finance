import { describe, expect, it } from "vitest";

import { LANDING, type LandingContent } from "./landing";

/** Clés et structure identiques FR/EN (les tableaux doivent avoir la même longueur). */
function shape(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(shape);
  if (value && typeof value === "object") {
    return Object.fromEntries(Object.entries(value).map(([key, item]) => [key, shape(item)]));
  }
  return typeof value;
}

const texts = (content: LandingContent) => JSON.stringify(content).toLowerCase();

describe("page publique (L15)", () => {
  it("le français et l'anglais ont exactement la même structure", () => {
    expect(shape(LANDING.en)).toEqual(shape(LANDING.fr));
  });

  it("les statuts des modules sont identiques dans les deux langues", () => {
    const status = (content: LandingContent) => content.modules.items.map((m) => [m.id, m.status]);
    expect(status(LANDING.en)).toEqual(status(LANDING.fr));
  });

  it("les modules non livrés ne sont jamais annoncés comme disponibles", () => {
    // Catalogue serveur : AI et PAYMENTS non livrés ; paie absente. ASSETS (V09c) et
    // ANALYTICS (V08c) sont livrés, désactivés par défaut (« sur activation »).
    const planned = ["paie", "paiements", "ia"];
    for (const content of Object.values(LANDING)) {
      for (const id of planned) {
        expect(content.modules.items.find((m) => m.id === id)?.status).toBe("planned");
      }
    }
  });

  it("aucun prix public n'est publié sans validation de DSIG", () => {
    for (const content of Object.values(LANDING)) {
      expect(content.pricing.offers.every((offer) => offer.price === null)).toBe(true);
    }
  });

  it("aucune revendication de certification, de conformité certifiée ni de disponibilité chiffrée", () => {
    for (const content of Object.values(LANDING)) {
      const all = texts(content);
      expect(all).not.toMatch(/certifié|certified|99[.,]9|garanti|guaranteed|n°\s?1|leader/);
      // Les certifications ne sont citées que dans la mention qui les dément.
      expect(all.split("iso 27001").length - 1).toBe(1);
    }
  });
});

describe("formulaire de démonstration (L15b)", () => {
  it("secteurs et tailles identiques dans les deux langues (valeurs acceptées par l'API)", () => {
    const values = (pairs: [string, string][]) => pairs.map(([value]) => value);
    expect(values(LANDING.en.demo.sectors)).toEqual(values(LANDING.fr.demo.sectors));
    expect(values(LANDING.en.demo.sizes)).toEqual(values(LANDING.fr.demo.sizes));
    expect(values(LANDING.fr.demo.sizes)).toEqual(["1-9", "10-49", "50-249", "250+"]);
  });
});
