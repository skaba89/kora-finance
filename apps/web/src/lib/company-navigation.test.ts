import { describe, expect, it } from "vitest";

import { companyNavigation, filterNavigation } from "./company-navigation";
import { fr } from "./i18n/fr";
import { en } from "./i18n/en";

const base = "/dossiers/test";

describe("navigation des dossiers", () => {
  it("conserve tous les 26 liens distincts pour un rôle autorisé (simulation + calendrier + abonnement + revue)", () => {
    const links = companyNavigation(base, fr.nav, () => true).flatMap(g => g.items);
    expect(links).toHaveLength(26);
    expect(new Set(links.map(i => i.href)).size).toBe(26);
    expect(links.map(i => i.href)).toContain(`${base}/budgets`);
    expect(links.map(i => i.href)).toContain(`${base}/simulation-fiscale`);
    expect(links.map(i => i.href)).toContain(`${base}/calendrier-fiscal`);
    expect(links.map(i => i.href)).toContain(`${base}/parametres/abonnement`);
  });
  it("ne transmet aucun lien métier non autorisé et masque les groupes vides", () => {
    const groups = companyNavigation(base, fr.nav, p => p === "sales:read");
    expect(groups.flatMap(g => g.items).map(i => i.href)).toEqual([base, `${base}/ventes`, "/dossiers?liste=1"]);
    expect(groups.map(g => g.label)).not.toContain(fr.nav.accounting);
    expect(filterNavigation(groups, "saisie")).toEqual([]);
  });
  it("recherche avec casse et accents indépendants en français et anglais", () => {
    const groups = companyNavigation(base, fr.nav, () => true);
    expect(filterNavigation(groups, " ECRITURES ").flatMap(g => g.items).map(i => i.href)).toEqual([`${base}/ecritures`]);
    expect(filterNavigation(companyNavigation(base, en.nav, () => true), "forecast").flatMap(g => g.items)[0]?.href).toBe(`${base}/tresorerie/previsions`);
    expect(filterNavigation(groups, "" )).toEqual(groups);
  });
});

describe("capacités configurées du dossier", () => {
  it("masque les nouveaux calculs désactivés sans masquer les historiques", () => {
    const links = companyNavigation(base, fr.nav, () => true, [
      { module: "forecast", configured_status: "dependency_disabled" },
      { module: "sales", configured_status: "disabled" },
      { module: "offline", configured_status: "disabled" },
    ]).flatMap(g => g.items).map(i => i.href);
    expect(links).not.toContain(`${base}/tresorerie/previsions`);
    expect(links).toContain(`${base}/ventes`);
    expect(links).toContain(`${base}/hors-connexion`);
  });
  it("affiche le prévisionnel actif uniquement si le RBAC le permet", () => {
    const capabilities = [{ module: "forecast", configured_status: "enabled" }] as const;
    expect(companyNavigation(base, en.nav, () => true, capabilities).flatMap(g => g.items).map(i => i.href)).toContain(`${base}/tresorerie/previsions`);
    expect(companyNavigation(base, en.nav, () => false, capabilities).flatMap(g => g.items).map(i => i.href)).not.toContain(`${base}/tresorerie/previsions`);
  });
});

it("réserve la revue automatique à la lecture des écritures (L5a)", () => {
  const hrefs = companyNavigation(base, fr.nav, permission => permission !== "entries:read").flatMap(g => g.items).map(i => i.href);
  expect(hrefs).not.toContain(`${base}/revue`);
});

it("sépare les domaines sans dupliquer les destinations", () => {
  const groups = companyNavigation(base, fr.nav, () => true);
  expect(groups.find(g => g.label === fr.nav.treasury)?.items.map(i => i.href)).toEqual([
    `${base}/tresorerie`, `${base}/tresorerie/previsions`,
  ]);
  expect(groups.find(g => g.label === fr.nav.statements)?.items.map(i => i.href)).toEqual([
    `${base}/etats-financiers`, `${base}/revue`,
  ]);
});

describe("modules livrés désactivés par défaut (V09c)", () => {
  it("masque les immobilisations sans capacité active déclarée par le serveur", () => {
    const hrefs = (capabilities?: Parameters<typeof companyNavigation>[3]) =>
      companyNavigation(base, fr.nav, () => true, capabilities).flatMap(g => g.items).map(i => i.href);
    expect(hrefs()).not.toContain(`${base}/immobilisations`);
    expect(hrefs([{ module: "assets", configured_status: "disabled" }])).not.toContain(`${base}/immobilisations`);
    expect(hrefs([{ module: "assets", configured_status: "enabled" }])).toContain(`${base}/immobilisations`);
    expect(hrefs([{ module: "analytics", configured_status: "dependency_disabled" }])).not.toContain(`${base}/analytique`);
    expect(hrefs([{ module: "analytics", configured_status: "enabled" }])).toContain(`${base}/analytique`);
  });
  it("respecte le RBAC même quand le module est actif", () => {
    const links = companyNavigation(base, fr.nav, p => p === "sales:read", [{ module: "assets", configured_status: "enabled" }]);
    expect(links.flatMap(g => g.items).map(i => i.href)).not.toContain(`${base}/immobilisations`);
  });
});

describe("paie en simulation (P17)", () => {
  const links = (allowed: (p: string) => boolean, status?: "enabled" | "disabled") =>
    companyNavigation(base, fr.nav, allowed, status && [{ module: "payroll", configured_status: status }]).flatMap(g => g.items).map(i => i.href);
  it("exige à la fois le module actif et la permission dédiée", () => {
    expect(links(() => true, "enabled")).toContain(`${base}/paie`);
    expect(links(() => true, "disabled")).not.toContain(`${base}/paie`);
    expect(links(() => true)).not.toContain(`${base}/paie`);
    expect(links(p => p !== "payroll:read", "enabled")).not.toContain(`${base}/paie`);
  });
});

describe("dossier de financement (L1)", () => {
  const links = (allowed: (p: string) => boolean, status?: "enabled" | "disabled") =>
    companyNavigation(base, fr.nav, allowed, status && [{ module: "funding", configured_status: status }]).flatMap(g => g.items).map(i => i.href);
  it("exige le module actif et la permission de partage", () => {
    expect(links(() => true, "enabled")).toContain(`${base}/financement`);
    expect(links(() => true, "disabled")).not.toContain(`${base}/financement`);
    expect(links(() => true)).not.toContain(`${base}/financement`);
    expect(links(p => p !== "funding:share", "enabled")).not.toContain(`${base}/financement`);
  });
});

describe("questions IA (7D)", () => {
  const links = (allowed: (p: string) => boolean, status?: "enabled" | "disabled") =>
    companyNavigation(base, fr.nav, allowed, status && [{ module: "ai", configured_status: status }]).flatMap(g => g.items).map(i => i.href);
  it("exige le module IA actif et la lecture des écritures", () => {
    expect(links(() => true, "enabled")).toContain(`${base}/assistant`);
    expect(links(() => true, "disabled")).not.toContain(`${base}/assistant`);
    expect(links(() => true)).not.toContain(`${base}/assistant`);
    expect(links(p => p !== "entries:read", "enabled")).not.toContain(`${base}/assistant`);
  });
});

describe("agents IA (A03c)", () => {
  const links = (allowed: (p: string) => boolean, status?: "enabled" | "disabled") =>
    companyNavigation(base, fr.nav, allowed, status && [{ module: "ai", configured_status: status }]).flatMap(g => g.items).map(i => i.href);
  it("exige le module IA actif et la lecture des écritures", () => {
    expect(links(() => true, "enabled")).toContain(`${base}/agents-ia`);
    expect(links(() => true, "disabled")).not.toContain(`${base}/agents-ia`);
    expect(links(() => true)).not.toContain(`${base}/agents-ia`);
    expect(links(p => p !== "entries:read", "enabled")).not.toContain(`${base}/agents-ia`);
  });
});
