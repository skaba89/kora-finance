import type { components } from "@/lib/api/schema";
import type { fr } from "@/lib/i18n/fr";

type Labels = typeof fr.nav;
type Capability = components["schemas"]["ModuleCapability"];

/** Le prévisionnel nécessite un nouveau calcul côté serveur. Les menus historiques
 * (ventes, achats, trésorerie et récupération offline) restent accessibles. */
export function moduleNavigationAllowed(path: string, capabilities: readonly Capability[]): boolean {
  if (path === "tresorerie/previsions") {
    return capabilities.some(c => c.module === "forecast" && c.configured_status === "enabled");
  }
  return true;
}

/** Modules livrés désactivés par défaut : visibles seulement si le serveur les déclare actifs. */
const OPT_IN_MODULES: Record<string, Capability["module"]> = { immobilisations: "assets", analytique: "analytics", paie: "payroll", financement: "funding", assistant: "ai", "agents-ia": "ai" };

function optInAllowed(path: string, capabilities?: readonly Capability[]): boolean {
  const required = OPT_IN_MODULES[path];
  if (required === undefined) return true;
  return capabilities?.some(c => c.module === required && c.configured_status === "enabled") ?? false;
}
type Item = { href: string; label: string; icon: string; exact?: boolean };
export type NavigationGroup = { label: string; items: Item[] };

/** Seuls les liens autorisés côté serveur sont transmis au navigateur. */
export function companyNavigation(base: string, t: Labels, allowed: (permission: string) => boolean, capabilities?: readonly Capability[]): NavigationGroup[] {
  const item = (path: string, label: string, icon: string, permission: string, exact = false) => ({
    href: `${base}/${path}`, label, icon, permission, exact, path,
  });
  const groups = [
    { label: t.management, items: [
      item("ventes", t.sales, "sales", "sales:read"),
      item("achats", t.purchases, "purchases", "purchases:read"),
      item("tiers", t.partners, "partners", "partners:read"),
    ] },
    { label: t.steering, items: [
      item("budgets", t.budgets, "budgets", "entries:read"),
      item("calendrier-fiscal", t.fiscalCalendar, "calendar", "taxes:read"),
      item("immobilisations", t.fixedAssets, "assets", "entries:read"),
      item("analytique", t.analytics, "analytics", "entries:read"),
      item("paie", t.payroll, "payroll", "payroll:read"),
      item("simulation-fiscale", t.fiscalSimulation, "taxes", "taxes:read"),
    ] },
    { label: t.treasury, items: [
      item("tresorerie", t.treasury, "treasury", "treasury:read", true),
      item("tresorerie/previsions", t.forecast, "forecast", "treasury:read"),
    ] },
    { label: t.accounting, items: [
      item("saisie-guidee", t.guided, "guided", "entries:write"),
      item("ecritures", t.entries, "entries", "entries:read"),
      item("balance", t.balance, "balance", "entries:read"),
      item("grand-livre", t.ledger, "ledger", "entries:read"),
      item("lettrage", t.lettering, "lettering", "entries:read"),
    ] },
    { label: t.statements, items: [
      item("etats-financiers", t.statements, "statements", "entries:read"),
      item("financement", t.funding, "funding", "funding:share"),
      item("revue", t.review, "review", "entries:read"),
      item("assistant", t.assistant, "assistant", "entries:read"),
      item("agents-ia", t.agents, "agents", "entries:read"),
    ] },
    { label: t.settings, items: [
      item("parametres/entreprise", t.company, "company", "company:read"),
      item("parametres/exercices", t.fiscalYears, "calendar", "fiscal_years:read"),
      item("parametres/plan-comptable", t.chart, "ledger", "accounts:read"),
      item("parametres/journaux", t.journals, "entries", "entries:read"),
      item("parametres/taxes", t.taxes, "taxes", "taxes:read"),
      item("parametres/utilisateurs", t.members, "partners", "members:read"),
      item("parametres/abonnement", t.commercialUsage, "company", "company:administer"),
    ] },
    { label: t.security, items: [
      item("journal-audit", t.audit, "audit", "audit:read"),
      item("hors-connexion", t.offline, "offline", "entries:write"),
    ] },
  ];
  return [
    { label: "", items: [{ href: base, label: t.dashboard, icon: "dashboard", exact: true }] },
    ...groups.map(group => ({ label: group.label, items: group.items.filter(i => allowed(i.permission) && optInAllowed(i.path, capabilities) && (capabilities === undefined || moduleNavigationAllowed(i.path, capabilities))).map(({ href, label, icon, exact }) => ({ href, label, icon, exact })) })).filter(group => group.items.length > 0),
    { label: "", items: [{ href: "/dossiers?liste=1", label: t.switchCompany, icon: "switch", exact: true }] },
  ];
}

const normalize = (value: string) => value.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase().trim();

export function filterNavigation(groups: NavigationGroup[], query: string): NavigationGroup[] {
  const term = normalize(query);
  if (!term) return groups;
  return groups.map(group => ({ ...group, items: group.items.filter(item => normalize(`${group.label} ${item.label}`).includes(term)) })).filter(group => group.items.length > 0);
}
