import type { components } from "@/lib/api/schema";

export type Module = components["schemas"]["Module"];

/** Libellés FR/EN des modules du catalogue (administration plateforme). */
export const MODULE_NAMES: Record<Module, [string, string]> = {
  sales: ["Ventes et facturation", "Sales and invoicing"],
  purchases: ["Achats", "Purchases"],
  accounting: ["Comptabilité", "Accounting"],
  treasury: ["Trésorerie", "Treasury"],
  imports: ["Imports comptables", "Accounting imports"],
  forecast: ["Prévisions de trésorerie", "Cash forecasts"],
  offline: ["Mode hors connexion", "Offline mode"],
  expenses: ["Notes de frais", "Expenses"],
  documents: ["Documents", "Documents"],
  ocr: ["Reconnaissance de documents", "Document recognition"],
  assets: ["Immobilisations", "Fixed assets"],
  analytics: ["Comptabilité analytique", "Analytics"],
  budgets: ["Budgets", "Budgets"],
  tax_reporting: ["Déclarations fiscales", "Tax reporting"],
  firm: ["Cabinet comptable", "Accounting firm"],
  funding: ["Financement", "Funding"],
  ai: ["Intelligence artificielle", "Artificial intelligence"],
  makitiplus: ["MakitiPlus", "MakitiPlus"],
  payments: ["Paiements", "Payments"],
  payroll: ["Paie (simulation)", "Payroll (simulation)"],
};

/**
 * Modules livrés proposés à la publication d'une offre. L'API reste l'autorité :
 * elle refuse (422) un module non livré ou une offre sans ses prérequis.
 */
export const OFFERABLE_MODULES: readonly Module[] = [
  "accounting", "sales", "purchases", "treasury", "forecast", "offline",
  "assets", "analytics", "budgets", "funding", "ai", "payroll",
];
