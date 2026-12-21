import type { Metadata } from "next";
import Link from "next/link";

import { PageHeader } from "@/components/page-header";
import {
  PurchaseOrderActionsCard,
  PurchaseOrderInvoicesCard,
  PurchaseOrderLinesCard,
  PurchaseOrderWorkflowCard,
} from "@/components/purchase-orders/purchase-order-detail";
import { orderStatusLabel, orderStatusTone } from "@/components/purchase-orders/labels";
import { Badge } from "@/components/ui/badge";
import { budgetLabel as formatBudgetLabel } from "@/components/purchase-orders/purchase-budgets";
import {
  can,
  getCompany,
  getPartners,
  getPurchaseBudgetCommitments,
  getPurchaseOrder,
} from "@/lib/dal";
import { getDictionary } from "@/lib/i18n/server";

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getDictionary();
  return { title: t.purchaseOrders.title };
}

/** Fiche d'un bon de commande : lignes, circuit de validation, factures issues
 * et actions permises par le statut et les droits (l'API reste juge). */
export default async function PurchaseOrderPage({
  params,
}: {
  params: Promise<{ lang: string; companyId: string; orderId: string }>;
}) {
  const { companyId, orderId } = await params;
  const [{ t }, company, order, partners, budgets] = await Promise.all([
    getDictionary(),
    getCompany(companyId),
    getPurchaseOrder(companyId, orderId),
    getPartners(companyId, { limit: 200, offset: 0 }),
    getPurchaseBudgetCommitments(companyId),
  ]);
  const po = t.purchaseOrders;
  const budget = budgets.items.find((item) => item.budget_id === order.budget_id);
  const budgetLabel = budget ? formatBudgetLabel(budget) : undefined;
  const supplier = partners.items.find((partner) => partner.id === order.partner_id)?.name ?? "—";
  const title = order.display_number ?? po.draftNumber;

  return (
    <>
      <PageHeader
        title={`${po.title} — ${title}`}
        subtitle={supplier}
        actions={<Badge variant={orderStatusTone(order.status)}>{orderStatusLabel(t, order.status)}</Badge>}
      />
      <p className="text-muted-foreground -mt-4 mb-4 text-xs">{po.noPostingNotice}</p>
      <p className="mb-4 text-sm">
        <Link
          href={`/dossiers/${companyId}/achats/commandes`}
          className="text-primary underline-offset-4 hover:underline"
        >
          {po.backToList}
        </Link>
      </p>
      <PurchaseOrderLinesCard order={order} t={t} />
      <PurchaseOrderActionsCard
        companyId={companyId}
        order={order}
        manage={can(company, "purchases:manage")}
        approve={can(company, "purchases:approve")}
        t={t}
      />
      <PurchaseOrderWorkflowCard order={order} budgetLabel={budgetLabel} t={t} />
      <PurchaseOrderInvoicesCard companyId={companyId} order={order} t={t} />
    </>
  );
}
