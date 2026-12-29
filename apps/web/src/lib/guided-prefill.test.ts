import { describe, expect, it } from "vitest";

import { hasPrefill, parsePrefill, prefillHref, validIsoDate, type PrefillChoices } from "./guided-prefill";

const CHOICES: PrefillChoices = {
  natures: [{ id: "n-701" }],
  treasury: [{ id: "t-571" }, { id: "t-521" }],
  target: null,
  parties: null,
  vatAllowed: true,
};

describe("pré-remplissage de la saisie guidée par l'URL", () => {
  it("reprend les valeurs valides, montant en chaîne de chiffres", () => {
    const prefill = parsePrefill(
      { montant: "1250000", date: "2026-12-05", nature: "n-701", tresorerie: "t-571", tva: "1", libelle: "  Vente   comptant ", reference: "FA-17" },
      CHOICES,
      0,
    );
    expect(prefill).toEqual({
      entryDate: "2026-12-05",
      amount: "1250000",
      natureId: "n-701",
      treasuryId: "t-571",
      targetId: null,
      partyId: null,
      vatIncluded: true,
      label: "Vente comptant",
      reference: "FA-17",
    });
  });

  it("convertit les unités mineures sans nombre flottant pour une devise à décimales", () => {
    expect(parsePrefill({ montant: "1250" }, CHOICES, 2).amount).toBe("12,50");
    expect(parsePrefill({ montant: "5" }, CHOICES, 2).amount).toBe("0,05");
    expect(parsePrefill({ montant: "123456789012345678" }, CHOICES, 0).amount).toBe("123456789012345678");
  });

  it.each(["0", "-5", "12.5", "1e6", "12 000", "0012", "1234567890123456789", "abc"])("ignore le montant douteux %s", (montant) => {
    expect(parsePrefill({ montant }, CHOICES, 0).amount).toBeNull();
  });

  it.each(["2026-02-30", "2026-13-01", "05/12/2026", "2026-1-5", "demain"])("ignore la date invalide %s", (date) => {
    expect(parsePrefill({ date }, CHOICES, 0).entryDate).toBeNull();
    expect(validIsoDate(date)).toBeNull();
  });

  it("ignore un identifiant absent des choix de l'opération", () => {
    const prefill = parsePrefill({ nature: "n-autre", tresorerie: "t-999", destination: "t-521", tiers: "p-411" }, CHOICES, 0);
    expect([prefill.natureId, prefill.treasuryId, prefill.targetId, prefill.partyId]).toEqual([null, null, null, null]);
  });

  it("ne coche la TVA que si l'opération la permet", () => {
    expect(parsePrefill({ tva: "1" }, { ...CHOICES, vatAllowed: false }, 0).vatIncluded).toBe(false);
    expect(parsePrefill({ tva: "oui" }, CHOICES, 0).vatIncluded).toBe(false);
  });

  it("ignore les paramètres répétés et tronque les textes", () => {
    const prefill = parsePrefill({ montant: ["100", "200"], libelle: "x".repeat(300) }, CHOICES, 0);
    expect(prefill.amount).toBeNull();
    expect(prefill.label).toHaveLength(200);
  });

  it("détecte la présence d'un pré-remplissage", () => {
    expect(hasPrefill({ operation: "VENTE_COMPTANT" })).toBe(false);
    expect(hasPrefill({ operation: "VENTE_COMPTANT", montant: "100" })).toBe(true);
  });

  it("construit un lien qui se relit à l'identique", () => {
    const href = prefillHref("/dossiers/c1/saisie-guidee", {
      operation: "VENTE_COMPTANT",
      entry_date: "2026-12-05",
      amount: "1250000",
      nature_account_id: "n-701",
      treasury_account_id: "t-571",
      target_treasury_account_id: null,
      party_account_id: null,
      vat_included: false,
      label: "Vente & co",
      reference: null,
    });
    expect(href.startsWith("/dossiers/c1/saisie-guidee?operation=VENTE_COMPTANT&")).toBe(true);
    const params = Object.fromEntries(new URL(href, "http://x").searchParams);
    const prefill = parsePrefill(params, CHOICES, 0);
    expect(prefill.amount).toBe("1250000");
    expect(prefill.label).toBe("Vente & co");
    expect(params.tva).toBeUndefined();
  });
});
