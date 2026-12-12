import "server-only";

import { notFound } from "next/navigation";

import { can, getCompany, getModuleCapabilities } from "@/lib/dal";
import { formatMoney } from "@/lib/format";
import { getDictionary } from "@/lib/i18n/server";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

/** Contexte des pages de paie (P17) : module actif ET permission dédiée, sinon « introuvable ».
 * L'API applique les mêmes contrôles ; ceci n'est qu'un masquage. */
export async function payrollPage(companyId: string, ...ids: string[]) {
  if (!ids.every(id => UUID.test(id))) notFound();
  const [company, { locale, t }, capabilities] = await Promise.all([getCompany(companyId), getDictionary(), getModuleCapabilities(companyId)]);
  const enabled = capabilities.some(c => c.module === "payroll" && c.configured_status === "enabled");
  if (!can(company, "payroll:read") || !enabled) notFound();
  const currency = company.company.currency;
  return {
    locale,
    t,
    currency,
    english: locale === "en",
    writable: can(company, "payroll:manage"),
    base: `/dossiers/${companyId}/paie`,
    tr: (fr: string, en: string) => (locale === "en" ? en : fr),
    money: (amount: string) => formatMoney(BigInt(amount), currency, locale),
  };
}

export function pageOffset(value: string | string[] | undefined): number {
  return typeof value === "string" && /^\d{1,8}$/.test(value) ? Number(value) : 0;
}
