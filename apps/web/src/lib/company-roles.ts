/**
 * Rôles attribuables sur un dossier d'entreprise (miroir de `COMPANY_ROLES` côté API,
 * `kora.tenancy.roles`). L'API reste seule juge des droits ; cette liste ne sert qu'aux
 * formulaires (choix du rôle) et à la validation des Server Actions.
 */

export const COMPANY_ROLES = [
  "PME_DIRIGEANT",
  "PME_COMPTABLE",
  "PME_LECTEUR",
  "PME_COMMERCIAL",
  "PME_ACHETEUR",
  "PME_APPROBATEUR",
  "PME_CAISSIER",
  "PME_RH",
] as const;

export type CompanyRole = (typeof COMPANY_ROLES)[number];

/** Rôle valide sinon lecture seule : jamais d'élévation par une valeur inattendue. */
export function companyRoleOrReader(value: string): CompanyRole {
  return (COMPANY_ROLES as readonly string[]).includes(value) ? (value as CompanyRole) : "PME_LECTEUR";
}
