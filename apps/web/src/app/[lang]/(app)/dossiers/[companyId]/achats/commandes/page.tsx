import type { Metadata } from "next";
import Link from "next/link";

import { PageHeader } from "@/components/page-header";
import {
  PurchaseOrderCreateCard,
  PurchaseOrdersFilters,
  PurchaseOrdersTable,
} from "@/components/purchase-orders/purchase-orders-list";
import { PURCHASE_ORDER_STATUSES } from "@/components/purchase-orders/labels";
import { budgetLabel } from "@/components/purchase-orders/purchase-budgets";
import { activeRateOptions } from "@/components/purchases/labels";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  can,
  getCompany,
  getModuleCapabilities,
  getPartners,
  getFiscalYears,
  getPurchaseBudgetCommitments,
  getPurchaseOrders,
  getTaxRates,
} from "@/lib/dal";
import { formatDate } from "@/lib/format";
import { interpolate } from "@/lib/i18n/interpolate";
import { getDictionary } from "@/lib/i18n/server";
import { tablePreferences, tableRange } from "@/lib/table-preferences";

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getDictionary();
  return { title: t.purchaseOrders.title };
}

/** Bons de commande fournisseurs (L03) : engagement d'achat soumis à
 * approbation (séparation des tâches) avant la facture fournisseur. Aucune
 * écriture comptable n'est passée à ce stade. */
export default async function PurchaseOrdersPage({
  params,
  searchParams,
}: {
  params: Promise<{ lang: string; companyId: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const [{ companyId }, query] = await Promise.all([params, searchParams]);
  const { size, page, offset } = tablePreferences(query);
  const status = PURCHASE_ORDER_STATUSES.find((value) => value === query.statut);
  const search = typeof query.q === "string" && query.q.trim() ? query.q.trim().slice(0, 100) : undefined;
  const [{ t }, company, orders, partners, taxRates, capabilities, budgets, fiscalYears] =
    await Promise.all([
      getDictionary(),
      getCompany(companyId),
      getPurchaseOrders(companyId, { status, q: search, limit: size, offset }),
      getPartners(companyId, { limit: 200, offset: 0 }),
      getTaxRates(companyId),
      getModuleCapabilities(companyId),
      getPurchaseBudgetCommitments(companyId),
      getFiscalYears(companyId),
    ]);
  const po = t.purchaseOrders;
  // Budgets de charges (V07) des exercices ouverts, libellés avec leur exercice.
  const openYears = new Map(
    fiscalYears
      .filter((year) => year.status === "OPEN")
      .map((year) => [year.id, `${formatDate(year.start_date)} – ${formatDate(year.end_date)}`]),
  );
  const budgetOptions = budgets.items
    .filter((budget) => openYears.has(budget.fiscal_year_id))
    .map((budget) => ({
      value: budget.budget_id,
      label: `${budgetLabel(budget)} (${openYears.get(budget.fiscal_year_id)})`,
    }));
  const manage = can(company, "purchases:manage");
  const canCreate =
    manage &&
    capabilities.some((row) => row.module === "purchases" && row.configured_status === "enabled");
  const base = `/dossiers/${companyId}/achats/commandes`;
  const range = tableRange(orders.total, offset, orders.items.length, size);
  const pageHref = (target: number) =>
    `${base}?${new URLSearchParams({
      ...(status ? { statut: status } : {}),
      ...(search ? { q: search } : {}),
      taille: String(size),
      page: String(target),
    })}`;

  return (
    <>
      <PageHeader
        title={po.title}
        subtitle={po.subtitle}
        actions={
          canCreate ? (
            <Button asChild className="min-h-11">
              <a href="#nouveau-bon">{po.createTitle}</a>
            </Button>
          ) : undefined
        }
      />
      <p className="text-muted-foreground -mt-4 mb-4 text-xs">{po.noPostingNotice}</p>
      <p className="mb-4 flex flex-wrap gap-4 text-sm">
        <Link href={`/dossiers/${companyId}/achats`} className="text-primary underline-offset-4 hover:underline">
          {po.backToPurchases}
        </Link>
        <Link href={`/dossiers/${companyId}/achats/budgets`} className="text-primary underline-offset-4 hover:underline">
          {po.budgetsLink}
        </Link>
      </p>

      <PurchaseOrdersFilters t={t} status={status} search={search} resetHref={base} />

      <Card>
        <CardHeader>
          <CardTitle>{po.listTitle}</CardTitle>
        </CardHeader>
        <CardContent>
          {orders.items.length === 0 ? (
            <p className="text-muted-foreground text-sm">
              {status || search || page > 1 || !canCreate ? po.noMatching : po.empty}
            </p>
          ) : (
            <PurchaseOrdersTable
              companyId={companyId}
              orders={orders}
              partnerNames={new Map(partners.items.map((partner) => [partner.id, partner.name]))}
              t={t}
            />
          )}
          <nav aria-label={t.table.pagination} className="mt-4 flex flex-wrap items-center justify-between gap-3 text-sm">
            <span className="text-muted-foreground">
              {interpolate(t.common.pageRange, { from: range.from, to: range.to, total: orders.total })}
            </span>
            <div className="flex gap-2">
              {page > 1 && (
                <Button asChild variant="outline">
                  <Link href={pageHref(Math.min(page - 1, range.lastPage))}>{t.common.previous}</Link>
                </Button>
              )}
              {page < range.lastPage && (
                <Button asChild variant="outline">
                  <Link href={pageHref(page + 1)}>{t.common.next}</Link>
                </Button>
              )}
            </div>
          </nav>
        </CardContent>
      </Card>

      {canCreate && (
        <PurchaseOrderCreateCard
          companyId={companyId}
          partners={partners.items}
          rateOptions={activeRateOptions(taxRates)}
          budgetOptions={budgetOptions}
          t={t}
        />
      )}
    </>
  );
}
