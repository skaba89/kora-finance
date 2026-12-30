import { describe, expect, it } from "vitest";

import { partnerPrefill, partnerPrefillHref } from "./partner-prefill";

const SOURCE = {
  name: "Société Guinéenne de Négoce SARL",
  is_client: false,
  is_supplier: true,
  contact_name: "Mamadou Bah",
  phone: "+224 622 12 34 56",
  email: "m.bah@sgn-guinee.com",
  address: "Quartier Almamya, Kaloum, Conakry",
  tax_id: "123456789 2Z",
  rccm: null,
};

describe("partnerPrefill", () => {
  it("reprend les valeurs contrôlées", () => {
    expect(partnerPrefill(SOURCE)).toEqual({
      name: "Société Guinéenne de Négoce SARL",
      isClient: false,
      isSupplier: true,
      contactName: "Mamadou Bah",
      phone: "+224 622 12 34 56",
      email: "m.bah@sgn-guinee.com",
      address: "Quartier Almamya, Kaloum, Conakry",
      taxId: "123456789 2Z",
      rccm: "",
    });
  });

  it("laisse vides les valeurs absentes et borne les longueurs", () => {
    const prefill = partnerPrefill({ ...SOURCE, name: null, phone: "  ", address: "A".repeat(400) });
    expect(prefill.name).toBe("");
    expect(prefill.phone).toBe("");
    expect(prefill.address).toHaveLength(300);
  });
});

describe("partnerPrefillHref", () => {
  it("ouvre le formulaire de la page Tiers", () => {
    expect(partnerPrefillHref("/dossiers/x/tiers", "abc")).toBe("/dossiers/x/tiers?proposition=abc#fiche-tiers");
  });
});
