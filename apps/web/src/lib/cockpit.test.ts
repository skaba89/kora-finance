import { describe, expect, it } from "vitest";

import {
  cockpitHas,
  cockpitProfileFor,
  cockpitProfileLabel,
  selectCockpit,
  type CompanyRole,
} from "./cockpit";

const FULL = [
  "entries:read",
  "entries:write",
  "fiscal_years:read",
  "taxes:read",
  "members:read",
  "treasury:read",
] as const;

const READ = [
  "entries:read",
  "fiscal_years:read",
  "taxes:read",
  "treasury:read",
  "partners:read",
  "sales:read",
  "purchases:read",
  "accounts:read",
  "company:read",
] as const;

describe("sélecteur de cockpit (P10-B)", () => {
  it("associe chaque rôle métier à un profil sans inventer de KPI", () => {
    expect(cockpitProfileFor("PME_DIRIGEANT").profile).toBe("dirigeant");
    expect(cockpitProfileFor("CABINET_ADMIN").profile).toBe("dirigeant");
    expect(cockpitProfileFor("PME_COMPTABLE").profile).toBe("comptable");
    expect(cockpitProfileFor("CABINET_COLLABORATEUR").profile).toBe("comptable");
    expect(cockpitProfileFor("PME_LECTEUR").profile).toBe("lecteur");
    expect(cockpitProfileFor("SUPER_ADMIN")).toEqual({ profile: "vide", kpis: [], blocks: [] });
    expect(cockpitProfileFor("PARTENAIRE_FINANCIER").kpis).toEqual([]);
  });

  it("le dirigeant conserve la position nette ; le comptable et le lecteur non", () => {
    expect(cockpitProfileFor("PME_DIRIGEANT").kpis).toContain("netPosition");
    expect(cockpitProfileFor("PME_COMPTABLE").kpis).not.toContain("netPosition");
    expect(cockpitProfileFor("PME_LECTEUR").kpis).not.toContain("netPosition");
    expect(cockpitProfileFor("PME_COMPTABLE").kpis).toEqual(
      expect.arrayContaining(["receivables", "payables", "treasury", "result"]),
    );
  });

  it("le lecteur n'a ni priorités ni actions rapides, même avec toutes les permissions", () => {
    const lecteur = selectCockpit("PME_LECTEUR", FULL);
    expect(lecteur.profile).toBe("lecteur");
    expect(cockpitHas(lecteur, "priorities")).toBe(false);
    expect(cockpitHas(lecteur, "quickActions")).toBe(false);
    expect(cockpitHas(lecteur, "kpis")).toBe(true);
    expect(cockpitHas(lecteur, "financialNav")).toBe(true);
    expect(cockpitHas(lecteur, "steering")).toBe(true);
  });

  it("sans entries:read, aucun KPI ni bloc financier n'apparaît", () => {
    const selection = selectCockpit("PME_DIRIGEANT", ["company:read", "members:read"]);
    expect(selection.kpis).toEqual([]);
    expect(cockpitHas(selection, "kpis")).toBe(false);
    expect(cockpitHas(selection, "financialNav")).toBe(false);
    expect(cockpitHas(selection, "quickActions")).toBe(false);
    expect(cockpitHas(selection, "setup")).toBe(true);
    expect(cockpitHas(selection, "modules")).toBe(true);
  });

  it("entries:write est exigé pour priorités et saisie rapide du dirigeant/comptable", () => {
    const dirigeantLecture = selectCockpit("PME_DIRIGEANT", READ);
    expect(cockpitHas(dirigeantLecture, "priorities")).toBe(false);
    expect(cockpitHas(dirigeantLecture, "quickActions")).toBe(false);
    expect(cockpitHas(dirigeantLecture, "kpis")).toBe(true);

    const comptable = selectCockpit("PME_COMPTABLE", FULL);
    expect(cockpitHas(comptable, "priorities")).toBe(true);
    expect(cockpitHas(comptable, "quickActions")).toBe(true);
    expect(comptable.kpis[0]).toBe("treasury");
  });

  it("libellés FR/EN stables pour la recette et l'attribut data-cockpit", () => {
    expect(cockpitProfileLabel("dirigeant", false).title).toBe("Cockpit dirigeant");
    expect(cockpitProfileLabel("comptable", true).title).toBe("Accountant cockpit");
    expect(cockpitProfileLabel("lecteur", false).title).toBe("Cockpit lecture seule");
  });

  it("tous les rôles CompanyRole sont couverts par le sélecteur", () => {
    const roles: CompanyRole[] = [
      "SUPER_ADMIN",
      "CABINET_ADMIN",
      "CABINET_COLLABORATEUR",
      "PME_DIRIGEANT",
      "PME_COMPTABLE",
      "PME_LECTEUR",
      "PME_COMMERCIAL",
      "PME_ACHETEUR",
      "PME_APPROBATEUR",
      "PME_CAISSIER",
      "PME_RH",
      "PARTENAIRE_FINANCIER",
    ];
    for (const role of roles) {
      const selection = selectCockpit(role, FULL);
      expect(selection.role).toBe(role);
      expect(["dirigeant", "comptable", "lecteur", "metier", "vide"]).toContain(selection.profile);
    }
  });

  it("rôles métier : espace limité aux modules, sans KPI ni bloc comptable", () => {
    const commercial = ["company:read", "partners:read", "partners:manage", "sales:read", "sales:manage"];
    for (const role of ["PME_COMMERCIAL", "PME_ACHETEUR", "PME_APPROBATEUR", "PME_CAISSIER", "PME_RH"] as const) {
      expect(cockpitProfileFor(role).profile).toBe("metier");
      const selection = selectCockpit(role, commercial);
      expect(selection.kpis).toEqual([]);
      expect(selection.blocks).toEqual(["modules"]);
      // Même avec toutes les permissions, le profil métier n'ajoute aucun bloc financier.
      expect(selectCockpit(role, FULL).blocks).toEqual(["modules"]);
    }
    expect(cockpitProfileLabel("metier", false).title).toBe("Votre espace");
    expect(cockpitProfileLabel("metier", true).title).toBe("Your workspace");
  });
});
