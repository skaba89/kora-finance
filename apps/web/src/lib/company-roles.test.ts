import { describe, expect, it } from "vitest";

import { COMPANY_ROLES, companyRoleOrReader } from "./company-roles";

describe("rôles de dossier (miroir de l'API)", () => {
  it("contient les trois rôles historiques et les cinq rôles métier", () => {
    expect(COMPANY_ROLES).toEqual([
      "PME_DIRIGEANT",
      "PME_COMPTABLE",
      "PME_LECTEUR",
      "PME_COMMERCIAL",
      "PME_ACHETEUR",
      "PME_APPROBATEUR",
      "PME_CAISSIER",
      "PME_RH",
    ]);
  });

  it("valeur inattendue ramenée à la lecture seule, jamais élevée", () => {
    expect(companyRoleOrReader("PME_CAISSIER")).toBe("PME_CAISSIER");
    expect(companyRoleOrReader("SUPER_ADMIN")).toBe("PME_LECTEUR");
    expect(companyRoleOrReader("CABINET_ADMIN")).toBe("PME_LECTEUR");
    expect(companyRoleOrReader("")).toBe("PME_LECTEUR");
  });
});
