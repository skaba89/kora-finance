/**
 * Cockpit financier personnalisé par profil (P10-B).
 *
 * Sélection pure des blocs et KPI déjà fournis par le DAL / dashboard.py.
 * Aucun chiffre inventé : le rôle choisit la vue, les permissions filtrent
 * ce qui est réellement accessible.
 */

import type { components } from "@/lib/api/schema";

export type CompanyRole = components["schemas"]["Role"];

/** Indicateurs issus de `getDashboard` (écritures validées uniquement). */
export type CockpitKpiId =
  | "treasury"
  | "revenue"
  | "expenses"
  | "result"
  | "receivables"
  | "payables"
  | "netPosition";

/** Blocs du tableau de bord dossier, hors KPI individuels. */
export type CockpitBlockId =
  | "kpis"
  | "priorities"
  | "steering"
  | "financialNav"
  | "modules"
  | "quickActions"
  | "chart"
  | "recent"
  | "setup"
  | "footnote";

/** Famille de vue affichée (plusieurs rôles peuvent partager le même profil). */
export type CockpitProfileId = "dirigeant" | "comptable" | "lecteur" | "metier" | "vide";

export type CockpitSelection = {
  profile: CockpitProfileId;
  role: CompanyRole;
  kpis: readonly CockpitKpiId[];
  blocks: readonly CockpitBlockId[];
};

const DIRIGEANT_KPIS: readonly CockpitKpiId[] = [
  "treasury",
  "revenue",
  "expenses",
  "result",
  "receivables",
  "payables",
  "netPosition",
];

const COMPTABLE_KPIS: readonly CockpitKpiId[] = [
  "treasury",
  "revenue",
  "expenses",
  "receivables",
  "payables",
  "result",
];

const LECTEUR_KPIS: readonly CockpitKpiId[] = [
  "treasury",
  "revenue",
  "expenses",
  "result",
  "receivables",
  "payables",
];

const DIRIGEANT_BLOCKS: readonly CockpitBlockId[] = [
  "kpis",
  "priorities",
  "steering",
  "financialNav",
  "modules",
  "quickActions",
  "chart",
  "recent",
  "setup",
  "footnote",
];

const COMPTABLE_BLOCKS: readonly CockpitBlockId[] = [
  "kpis",
  "priorities",
  "steering",
  "financialNav",
  "modules",
  "quickActions",
  "chart",
  "recent",
  "setup",
  "footnote",
];

const LECTEUR_BLOCKS: readonly CockpitBlockId[] = [
  "kpis",
  "steering",
  "financialNav",
  "modules",
  "chart",
  "recent",
  "setup",
  "footnote",
];

/** Rôles métier (commercial, achats, caisse, paie) : sans lecture comptable, l'accueil
 * se limite aux modules autorisés ; chaque écran filtre ensuite par permission. */
const METIER_BLOCKS: readonly CockpitBlockId[] = ["modules"];

/** Profil métier par rôle effectif (résolu côté API, exposé sur le dossier). */
export function cockpitProfileFor(role: CompanyRole): {
  profile: CockpitProfileId;
  kpis: readonly CockpitKpiId[];
  blocks: readonly CockpitBlockId[];
} {
  switch (role) {
    case "PME_DIRIGEANT":
    case "CABINET_ADMIN":
      return { profile: "dirigeant", kpis: DIRIGEANT_KPIS, blocks: DIRIGEANT_BLOCKS };
    case "PME_COMPTABLE":
    case "CABINET_COLLABORATEUR":
      return { profile: "comptable", kpis: COMPTABLE_KPIS, blocks: COMPTABLE_BLOCKS };
    case "PME_LECTEUR":
      return { profile: "lecteur", kpis: LECTEUR_KPIS, blocks: LECTEUR_BLOCKS };
    case "PME_COMMERCIAL":
    case "PME_ACHETEUR":
    case "PME_APPROBATEUR":
    case "PME_CAISSIER":
    case "PME_RH":
      return { profile: "metier", kpis: [], blocks: METIER_BLOCKS };
    case "SUPER_ADMIN":
    case "PARTENAIRE_FINANCIER":
      return { profile: "vide", kpis: [], blocks: [] };
  }
}

const BLOCK_PERMISSION: Record<CockpitBlockId, string | null> = {
  kpis: "entries:read",
  priorities: "entries:write",
  steering: "entries:read",
  financialNav: "entries:read",
  modules: null,
  quickActions: "entries:write",
  chart: "entries:read",
  recent: "entries:read",
  setup: null,
  footnote: "entries:read",
};

/**
 * Vue cockpit effective : profil du rôle ∩ permissions du dossier.
 * Les KPI ne sont exposés que si `entries:read` est présent (même source DAL).
 */
export function selectCockpit(role: CompanyRole, permissions: readonly string[]): CockpitSelection {
  const allowed = new Set(permissions);
  const base = cockpitProfileFor(role);
  const blocks = base.blocks.filter((block) => {
    const need = BLOCK_PERMISSION[block];
    return need === null || allowed.has(need);
  });
  const kpis = allowed.has("entries:read") && blocks.includes("kpis") ? base.kpis : [];
  return { profile: base.profile, role, kpis, blocks };
}

export function cockpitHas(selection: CockpitSelection, block: CockpitBlockId): boolean {
  return selection.blocks.includes(block);
}

/** Libellés FR/EN du bandeau de profil (présentation uniquement). */
export function cockpitProfileLabel(profile: CockpitProfileId, english: boolean): { title: string; hint: string } {
  if (english) {
    switch (profile) {
      case "dirigeant":
        return {
          title: "Owner cockpit",
          hint: "Cash, performance and collection overview from posted entries.",
        };
      case "comptable":
        return {
          title: "Accountant cockpit",
          hint: "Drafts, receivables and payables to clear before closing.",
        };
      case "lecteur":
        return {
          title: "Read-only cockpit",
          hint: "Indicators and reports you are allowed to consult.",
        };
      case "metier":
        return {
          title: "Your workspace",
          hint: "The modules of your role in this company file.",
        };
      case "vide":
        return {
          title: "No company cockpit",
          hint: "This role has no access to company financial data.",
        };
    }
  }
  switch (profile) {
    case "dirigeant":
      return {
        title: "Cockpit dirigeant",
        hint: "Trésorerie, performance et recouvrement à partir des écritures validées.",
      };
    case "comptable":
      return {
        title: "Cockpit comptable",
        hint: "Brouillons, créances et dettes à traiter avant clôture.",
      };
    case "lecteur":
      return {
        title: "Cockpit lecture seule",
        hint: "Indicateurs et états que vos droits vous permettent de consulter.",
      };
    case "metier":
      return {
        title: "Votre espace",
        hint: "Les modules de votre rôle dans ce dossier.",
      };
    case "vide":
      return {
        title: "Aucun cockpit dossier",
        hint: "Ce rôle n'a pas accès aux données financières du dossier.",
      };
  }
}
