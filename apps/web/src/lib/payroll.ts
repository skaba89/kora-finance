import type { components } from "@/lib/api/schema";
import type { Locale } from "@/lib/i18n/config";

/** Libellés FR/EN de la paie simulée (P17). Les clés viennent du contrat d'API :
 * un code ajouté côté serveur sans libellé fait échouer la vérification des types. */

type Schemas = components["schemas"];
export type ContractKind = Schemas["PayrollContractOut"]["kind"];
export type RunStatus = Schemas["PayrollRunDetail"]["status"];
export type ItemKind = Schemas["PayrollItemOut"]["kind"];
export type WarningCode = Schemas["PayrollSlipRow"]["warnings"][number];
export type CheckCode = Schemas["PayrollCheckOut"]["code"];
export type ProposalCode = Schemas["PayrollProposalLineOut"]["code"];

type Labels<K extends string> = Record<K, readonly [fr: string, en: string]>;

export const CONTRACT_KINDS: Labels<ContractKind> = {
  CDI: ["CDI", "Permanent"],
  CDD: ["CDD", "Fixed-term"],
  STAGE: ["Stage", "Internship"],
  AUTRE: ["Autre", "Other"],
};

export const RUN_STATUSES: Labels<RunStatus> = {
  DRAFT: ["Brouillon", "Draft"],
  FINALIZED: ["Arrêté", "Finalised"],
  CANCELLED: ["Annulé", "Cancelled"],
};

export const ITEM_KINDS: Labels<ItemKind> = {
  PRIME: ["Prime", "Bonus"],
  INDEMNITE: ["Indemnité", "Allowance"],
  HEURES_SUPPLEMENTAIRES: ["Heures supplémentaires", "Overtime"],
  ABSENCE: ["Absence", "Absence"],
  AVANCE: ["Avance sur salaire", "Salary advance"],
  AUTRE_RETENUE: ["Autre retenue", "Other deduction"],
};

export const WARNINGS: Labels<WarningCode> = {
  ENTRY_DURING_MONTH: [
    "Entrée en cours de mois : salaire de base repris en entier, sans prorata. Ajustez par une absence en montant si nécessaire.",
    "Joined during the month: full base salary used, no pro rata. Adjust with an absence amount if needed.",
  ],
  EXIT_DURING_MONTH: [
    "Sortie en cours de mois : salaire de base repris en entier, sans prorata. Ajustez par une absence en montant si nécessaire.",
    "Left during the month: full base salary used, no pro rata. Adjust with an absence amount if needed.",
  ],
  CONTRACT_PARTIAL_MONTH: [
    "Le contrat ne couvre pas tout le mois : salaire de base repris en entier, sans prorata.",
    "The contract does not cover the whole month: full base salary used, no pro rata.",
  ],
  SEVERAL_CONTRACTS: [
    "Plusieurs contrats dans le mois : seul le dernier est retenu, sans prorata.",
    "Several contracts in the month: only the latest one is used, no pro rata.",
  ],
  CONTRACT_KIND_UNVERIFIED: [
    "Régime social et fiscal de ce type de contrat non vérifié : règles générales appliquées.",
    "Social and tax treatment of this contract type not verified: general rules applied.",
  ],
  BELOW_CNSS_FLOOR: [
    "Brut inférieur au plancher CNSS publié, dont la portée n'est pas établie : plancher non appliqué.",
    "Gross pay below the published CNSS floor, whose scope is not established: floor not applied.",
  ],
  ITEMS_TO_VALIDATE: [
    "Éléments variables intégrés sans exonération ni majoration : à valider par un expert-comptable guinéen.",
    "Variable items included with no exemption or uplift: to be validated by a Guinean chartered accountant.",
  ],
};

export const CHECKS: Labels<CheckCode> = {
  GROSS: ["Brut = base + gains − absences", "Gross = base + earnings − absences"],
  NET_PAYABLE: ["Net à payer = brut − CNSS salariale − RTS − avances et retenues", "Net payable = gross − employee CNSS − RTS − advances and deductions"],
  EMPLOYER_COST: ["Coût employeur = brut + CNSS patronale + VF", "Employer cost = gross + employer CNSS + VF"],
  ITEMS_GAINS: ["Gains saisis repris dans les bulletins", "Earnings entered match the payslips"],
  ITEMS_ABSENCES: ["Absences saisies reprises dans les bulletins", "Absences entered match the payslips"],
  ITEMS_DEDUCTIONS: ["Avances et retenues saisies reprises dans les bulletins", "Advances and deductions entered match the payslips"],
};

export const PROPOSAL_LINES: Labels<ProposalCode> = {
  GROSS: ["Rémunérations brutes (661 ou 662 selon la nationalité)", "Gross pay (661 or 662 depending on nationality)"],
  CNSS_EMPLOYER: ["CNSS, part patronale", "CNSS, employer share"],
  VF_EXPENSE: ["Versement forfaitaire sur les salaires", "Flat-rate payroll levy (VF)"],
  NET_PAYABLE: ["Net à payer aux salariés", "Net payable to employees"],
  CNSS_DUE: ["CNSS à verser", "CNSS payable"],
  RTS_DUE: ["Retenue à la source (RTS) à verser", "Withholding tax (RTS) payable"],
  VF_DUE: ["Versement forfaitaire à verser", "Flat-rate levy (VF) payable"],
  ADVANCES: ["Avances sur salaire récupérées", "Salary advances recovered"],
  OTHER_DEDUCTIONS: ["Autres retenues : contrepartie à déterminer", "Other deductions: counterpart to be determined"],
};

export function label<K extends string>(labels: Labels<K>, key: K, locale: Locale): string {
  return labels[key][locale === "en" ? 1 : 0];
}

export function options<K extends string>(labels: Labels<K>, locale: Locale): { value: K; label: string }[] {
  return (Object.keys(labels) as K[]).map(value => ({ value, label: label(labels, value, locale) }));
}

/** « 2026-03-01 » → « mars 2026 » (dates ISO sans fuseau). */
export function monthLabel(period: string, locale: Locale): string {
  const [year, month] = period.split("-").map(Number);
  return new Intl.DateTimeFormat(locale === "en" ? "en-GB" : "fr-FR", { month: "long", year: "numeric", timeZone: "UTC" })
    .format(new Date(Date.UTC(year ?? 1970, (month ?? 1) - 1, 1)));
}

/** Douze mois pour une liste déroulante. */
export function monthOptions(locale: Locale): { value: string; label: string }[] {
  const format = new Intl.DateTimeFormat(locale === "en" ? "en-GB" : "fr-FR", { month: "long", timeZone: "UTC" });
  return Array.from({ length: 12 }, (_, index) => ({ value: String(index + 1), label: format.format(new Date(Date.UTC(2026, index, 1))) }));
}
