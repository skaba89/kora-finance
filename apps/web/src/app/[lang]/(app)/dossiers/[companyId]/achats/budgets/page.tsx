import type { Metadata } from "next";
import Link from "next/link";

import { PageHeader } from "@/components/page-header";
import {
  PurchaseApprovalRulesCard,
  PurchaseBudgetsCard,
} from "@/components/purchase-orders/purchase-budgets";
import {
  can,
  getCompany,
  getFiscalYears,
  getPurchaseApprovalRules,
  getPurchaseBudgetCommitments,
} from "@/lib/dal";
import { formatDate } from "@/lib/format";
import { getDictionary } from "@/lib/i18n/server";

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getDictionary();
  return { title: t.purchaseBudgets.title };
}

/** Engagements des bons de commande sur les budgets de charges (V07) et règles
 * d'approbation datées (L04). Lecture pour les personnes qui voient les achats ;
 * nouvelle version des règles réservée aux approbateurs (`purchases:approve`).
 * Aucune écriture comptable. */
export default async function PurchaseBudgetsPage({
  params,
}: {
  params: Promise<{ lang: string; companyId: string }>;
}) {
  const { companyId } = await params;
  const [{ t }, company, budgets, rules, fiscalYears] = await Promise.all([
    getDictionary(),
    getCompany(companyId),
    getPurchaseBudgetCommitments(companyId),
    getPurchaseApprovalRules(companyId),
    getFiscalYears(companyId),
  ]);
  const pb = t.purchaseBudgets;
  const manage = can(company, "purchases:approve");
  const currency = company.company.currency;
  const allYears = fiscalYears.map((year) => ({
    value: year.id,
    label: `${formatDate(year.start_date)} – ${formatDate(year.end_date)}`,
  }));
  // Date du jour à Conakry (UTC) pour le minimum de la date d'effet.
  const today = new Date().toISOString().slice(0, 10);

  return (
    <>
      <PageHeader title={pb.title} subtitle={pb.subtitle} />
      <p className="text-muted-foreground -mt-4 mb-2 text-xs">{pb.noPostingNotice}</p>
      <p className="text-muted-foreground mb-4 text-xs">{pb.expertNotice}</p>
      <p className="mb-4 text-sm">
        <Link
          href={`/dossiers/${companyId}/achats/commandes`}
          className="text-primary underline-offset-4 hover:underline"
        >
          {pb.backToOrders}
        </Link>
      </p>
      <PurchaseBudgetsCard
        companyId={companyId}
        budgets={budgets}
        years={allYears}
        currency={currency}
        t={t}
      />
      <PurchaseApprovalRulesCard
        companyId={companyId}
        rules={rules}
        currency={currency}
        manage={manage}
        today={today}
        t={t}
      />
    </>
  );
}
