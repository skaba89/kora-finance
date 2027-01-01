import Link from "next/link";

import { DataTable } from "@/components/data-table";
import { ActionForm } from "@/components/forms/action-form";
import { Field } from "@/components/forms/field";
import { InlineAction } from "@/components/forms/inline-action";
import { purchasesDisplayNumber, purchasesStatusLabel } from "@/components/purchases/labels";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import {
  approvePurchaseOrderAction,
  cancelPurchaseOrderAction,
  deletePurchaseOrderAction,
  invoicePurchaseOrderAction,
  rejectPurchaseOrderAction,
  submitPurchaseOrderAction,
} from "@/lib/actions/purchase-orders";
import { formatDate, formatDateTime, formatMoney, formatRate } from "@/lib/format";
import { type Dictionary, formatQuantity, type PurchaseOrderDetail } from "./labels";

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col gap-0.5">
      <dt className="text-muted-foreground text-xs">{label}</dt>
      <dd className="text-sm">{value}</dd>
    </div>
  );
}

/** Lignes et totaux du bon (montants en chaînes, formatés en BigInt). */
export function PurchaseOrderLinesCard({ order, t }: { order: PurchaseOrderDetail; t: Dictionary }) {
  const po = t.purchaseOrders;
  const money = (value: string) => formatMoney(BigInt(value), order.currency);
  return (
    <Card>
      <CardHeader>
        <CardTitle>{po.linesTitle}</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        <DataTable label={po.linesTitle}>
          <TableHeader>
            <TableRow>
              <TableHead>{po.lineColumns.label}</TableHead>
              <TableHead className="text-right">{po.lineColumns.quantity}</TableHead>
              <TableHead className="hidden text-right sm:table-cell">{po.lineColumns.unitPrice}</TableHead>
              <TableHead className="hidden text-right sm:table-cell">{po.lineColumns.discount}</TableHead>
              <TableHead className="hidden sm:table-cell">{po.lineColumns.tax}</TableHead>
              <TableHead className="text-right">{po.lineColumns.ttc}</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {order.lines.map((line) => (
              <TableRow key={line.line_no}>
                <TableCell>{line.label}</TableCell>
                <TableCell className="text-right tabular-nums">{formatQuantity(line.quantity)}</TableCell>
                <TableCell className="hidden text-right tabular-nums sm:table-cell">{money(line.unit_price_ht)}</TableCell>
                <TableCell className="hidden text-right tabular-nums sm:table-cell">
                  {line.discount_bp > 0 ? formatRate(line.discount_bp) : "—"}
                </TableCell>
                <TableCell className="hidden sm:table-cell">
                  {line.tax_bp_snapshot != null ? formatRate(line.tax_bp_snapshot) : `${po.exempt} — ${line.tax_exempt_reason ?? ""}`}
                </TableCell>
                <TableCell className="text-right tabular-nums">{money(line.line_ttc)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </DataTable>
        <dl className="grid gap-3 sm:grid-cols-4">
          <Row label={po.totalHt} value={money(order.total_ht)} />
          <Row label={po.totalTax} value={money(order.total_tax)} />
          <Row label={po.totalTtc} value={money(order.total_ttc)} />
          <Row label={po.invoicedTotal} value={money(order.invoiced_ttc)} />
        </dl>
      </CardContent>
    </Card>
  );
}

/** Traçabilité du circuit : soumission, décision, auto-validation, annulation. */
export function PurchaseOrderWorkflowCard({
  order,
  budgetLabel,
  t,
}: {
  order: PurchaseOrderDetail;
  /** Libellé du budget engagé, s'il y en a un (L04). */
  budgetLabel?: string;
  t: Dictionary;
}) {
  const po = t.purchaseOrders;
  return (
    <Card className="mt-6">
      <CardHeader>
        <CardTitle>{po.workflowTitle}</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <dl className="grid gap-3 sm:grid-cols-3">
          <Row label={po.createdAt} value={formatDateTime(order.created_at)} />
          <Row label={po.orderDate} value={formatDate(order.order_date)} />
          {order.expected_on ? <Row label={po.expectedOn} value={formatDate(order.expected_on)} /> : null}
          {order.reference ? <Row label={po.reference} value={order.reference} /> : null}
          <Row label={po.budget} value={budgetLabel ?? po.budgetNone} />
          {order.submitted_at ? <Row label={po.submittedAt} value={formatDateTime(order.submitted_at)} /> : null}
          {order.decided_at ? <Row label={po.decidedAt} value={formatDateTime(order.decided_at)} /> : null}
          {order.decision_comment ? <Row label={po.decisionComment} value={order.decision_comment} /> : null}
          {order.cancelled_at ? <Row label={po.cancelledAt} value={formatDateTime(order.cancelled_at)} /> : null}
          {order.cancel_reason ? <Row label={po.cancelReason} value={order.cancel_reason} /> : null}
        </dl>
        {order.notes ? <p className="text-sm whitespace-pre-line">{order.notes}</p> : null}
        {order.self_approved ? (
          <p role="note" className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-100">
            {po.selfApproved}
          </p>
        ) : null}
        {order.over_budget ? (
          <p className="rounded-md border border-red-300 bg-red-50 p-3 text-sm text-red-900 dark:border-red-800 dark:bg-red-950 dark:text-red-100">
            {po.overBudget}
          </p>
        ) : null}
        <p className="text-muted-foreground text-xs">{po.approvalNotice}</p>
      </CardContent>
    </Card>
  );
}

/** Factures fournisseurs créées à partir du bon (brouillons ou émises). */
export function PurchaseOrderInvoicesCard({
  companyId,
  order,
  t,
}: {
  companyId: string;
  order: PurchaseOrderDetail;
  t: Dictionary;
}) {
  const po = t.purchaseOrders;
  return (
    <Card className="mt-6">
      <CardHeader>
        <CardTitle>{po.invoicesTitle}</CardTitle>
      </CardHeader>
      <CardContent>
        {order.invoices.length === 0 ? (
          <p className="text-muted-foreground text-sm">{po.invoicesEmpty}</p>
        ) : (
          <ul className="space-y-2">
            {order.invoices.map((invoice) => (
              <li key={invoice.id} className="flex flex-wrap items-center gap-3 text-sm">
                <span className="font-medium">
                  {invoice.number != null ? purchasesDisplayNumber("supplier_invoice", invoice.number, invoice.display_number) : po.invoiceDraft}
                </span>
                <Badge variant={invoice.status === "CANCELLED" ? "destructive" : invoice.status === "DRAFT" ? "secondary" : "default"}>
                  {purchasesStatusLabel(t.purchases, invoice.status)}
                </Badge>
                <span className="tabular-nums">{formatMoney(BigInt(invoice.total_ttc), order.currency)}</span>
              </li>
            ))}
          </ul>
        )}
        <Link
          href={`/dossiers/${companyId}/achats#documents-achats`}
          className="text-primary mt-3 inline-flex min-h-11 items-center text-sm font-medium underline-offset-4 hover:underline"
        >
          {po.openPurchases}
        </Link>
      </CardContent>
    </Card>
  );
}

/** Actions disponibles selon le statut et les droits ; l'API reste juge
 * (séparation des tâches, facture vivante, exercice ouvert). */
export function PurchaseOrderActionsCard({
  companyId,
  order,
  manage,
  approve,
  t,
}: {
  companyId: string;
  order: PurchaseOrderDetail;
  manage: boolean;
  approve: boolean;
  t: Dictionary;
}) {
  const po = t.purchaseOrders;
  const pending = t.common.pending;
  const id = order.id;
  const fullyInvoiced = BigInt(order.invoiced_ttc) >= BigInt(order.total_ttc);
  const canSubmit = manage && order.status === "DRAFT";
  const canDecide = approve && order.status === "SUBMITTED";
  const canInvoice = manage && order.status === "APPROVED" && !fullyInvoiced;
  const canCancel = manage && (order.status === "SUBMITTED" || order.status === "APPROVED");
  const any = canSubmit || canDecide || canInvoice || canCancel;
  return (
    <Card className="mt-6">
      <CardHeader>
        <CardTitle>{po.actionsTitle}</CardTitle>
      </CardHeader>
      <CardContent className="space-y-6">
        {!any ? <p className="text-muted-foreground text-sm">{po.noActions}</p> : null}
        {canSubmit ? (
          <div className="flex flex-wrap gap-3">
            <InlineAction
              action={submitPurchaseOrderAction.bind(null, companyId, id)}
              confirm={po.confirmSubmit}
              label={po.submit}
              pendingLabel={pending}
              variant="secondary"
              showSuccess
            />
            <InlineAction
              action={deletePurchaseOrderAction.bind(null, companyId, id)}
              confirm={po.confirmRemove}
              label={po.remove}
              pendingLabel={pending}
              variant="destructive"
            />
          </div>
        ) : null}
        {canInvoice ? (
          <InlineAction
            action={invoicePurchaseOrderAction.bind(null, companyId, id)}
            confirm={po.confirmInvoice}
            label={po.invoice}
            pendingLabel={pending}
            variant="secondary"
            showSuccess
          />
        ) : null}
        {canDecide ? (
          <div className="grid gap-6 sm:grid-cols-2">
            <ActionForm
              action={approvePurchaseOrderAction.bind(null, companyId, id)}
              className="space-y-3"
              submitLabel={po.approve}
              pendingLabel={pending}
            >
              <Field
                label={po.approveComment}
                name="comment"
                id="bon-commande-commentaire"
                maxLength={1000}
                hint={order.budget_id ? po.approveBudgetHint : undefined}
              />
            </ActionForm>
            <ActionForm
              action={rejectPurchaseOrderAction.bind(null, companyId, id)}
              className="space-y-3"
              submitLabel={po.reject}
              pendingLabel={pending}
              variant="destructive"
            >
              <Field label={po.rejectReason} name="reason" id="bon-commande-motif-refus" required maxLength={1000} />
            </ActionForm>
          </div>
        ) : null}
        {canCancel ? (
          <ActionForm
            action={cancelPurchaseOrderAction.bind(null, companyId, id)}
            className="max-w-md space-y-3"
            submitLabel={po.cancel}
            pendingLabel={pending}
            variant="outline"
            confirm={po.confirmCancel}
          >
            <Field label={po.cancelReasonField} name="reason" id="bon-commande-motif-annulation" required maxLength={1000} />
          </ActionForm>
        ) : null}
      </CardContent>
    </Card>
  );
}
