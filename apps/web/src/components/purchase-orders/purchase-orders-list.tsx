import Link from "next/link";

import { DataTable } from "@/components/data-table";
import { ActionForm } from "@/components/forms/action-form";
import { Field, SelectField } from "@/components/forms/field";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { createPurchaseOrderAction } from "@/lib/actions/purchase-orders";
import { DOCUMENT_LINE_SLOTS } from "@/lib/document-lines";
import { formatDate, formatMoney } from "@/lib/format";
import {
  type Dictionary,
  orderStatusLabel,
  orderStatusTone,
  PURCHASE_ORDER_STATUSES,
  type PurchaseOrdersPage,
} from "./labels";

/** Filtres en GET : l'état de la liste reste partageable par URL. */
export function PurchaseOrdersFilters({
  t,
  status,
  search,
  resetHref,
}: {
  t: Dictionary;
  status?: string;
  search?: string;
  resetHref: string;
}) {
  const po = t.purchaseOrders;
  return (
    <form
      key={JSON.stringify([status, search])}
      method="get"
      className="mb-4 flex flex-wrap items-end gap-3 rounded-xl border bg-card p-4 text-sm"
    >
      <label className="flex flex-col gap-1">
        <span className="text-muted-foreground text-xs">{po.filterStatus}</span>
        <select
          name="statut"
          defaultValue={status ?? ""}
          className="border-input bg-background min-h-11 max-w-full rounded-lg border px-3 text-sm"
        >
          <option value="">{po.filterAll}</option>
          {PURCHASE_ORDER_STATUSES.map((value) => (
            <option key={value} value={value}>
              {orderStatusLabel(t, value)}
            </option>
          ))}
        </select>
      </label>
      <label className="flex flex-col gap-1">
        <span className="text-muted-foreground text-xs">{po.filterSearch}</span>
        <input
          name="q"
          defaultValue={search ?? ""}
          maxLength={100}
          className="border-input bg-background min-h-11 rounded-lg border px-3 text-sm"
        />
      </label>
      <Button type="submit" className="min-h-11">
        {po.filterApply}
      </Button>
      <Button asChild variant="ghost" className="min-h-11">
        <a href={resetHref}>{po.filterReset}</a>
      </Button>
    </form>
  );
}

/** Liste des bons de commande (montants en chaînes de chiffres, formatés en BigInt). */
export function PurchaseOrdersTable({
  companyId,
  orders,
  partnerNames,
  t,
}: {
  companyId: string;
  orders: PurchaseOrdersPage;
  partnerNames: Map<string, string>;
  t: Dictionary;
}) {
  const po = t.purchaseOrders;
  return (
    <DataTable label={po.listTitle}>
      <TableHeader>
        <TableRow>
          <TableHead>{po.columns.number}</TableHead>
          <TableHead>{po.columns.supplier}</TableHead>
          <TableHead className="hidden sm:table-cell">{po.columns.date}</TableHead>
          <TableHead className="text-right">{po.columns.total}</TableHead>
          <TableHead className="hidden text-right sm:table-cell">{po.columns.invoiced}</TableHead>
          <TableHead>{po.columns.status}</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {orders.items.map((order) => (
          <TableRow key={order.id}>
            <TableCell>
              <Link
                href={`/dossiers/${companyId}/achats/commandes/${order.id}`}
                className="text-primary font-medium underline-offset-4 hover:underline"
              >
                {order.display_number ?? po.draftNumber}
              </Link>
            </TableCell>
            <TableCell>{partnerNames.get(order.partner_id) ?? "—"}</TableCell>
            <TableCell className="hidden sm:table-cell">{formatDate(order.order_date)}</TableCell>
            <TableCell className="text-right tabular-nums">
              {formatMoney(BigInt(order.total_ttc), order.currency)}
            </TableCell>
            <TableCell className="hidden text-right tabular-nums sm:table-cell">
              {order.invoiced_count > 0 ? formatMoney(BigInt(order.invoiced_ttc), order.currency) : "—"}
            </TableCell>
            <TableCell>
              <Badge variant={orderStatusTone(order.status)}>{orderStatusLabel(t, order.status)}</Badge>
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </DataTable>
  );
}

/** Création d'un brouillon : 3 lignes au plus, TVA par taux ou exonération
 * motivée. Rien n'est écrit en comptabilité ; le numéro BC vient à la soumission. */
export function PurchaseOrderCreateCard({
  companyId,
  partners,
  rateOptions,
  budgetOptions,
  t,
}: {
  companyId: string;
  partners: { id: string; name: string }[];
  rateOptions: { value: string; label: string }[];
  /** Budgets d'achat proposés (libellé et exercice) ; l'API vérifie l'exercice. */
  budgetOptions: { value: string; label: string }[];
  t: Dictionary;
}) {
  const po = t.purchaseOrders;
  const p = t.purchases;
  return (
    <Card id="nouveau-bon" className="mt-6 scroll-mt-4">
      <CardHeader>
        <CardTitle>{po.createTitle}</CardTitle>
      </CardHeader>
      <CardContent>
        <ActionForm
          action={createPurchaseOrderAction.bind(null, companyId)}
          className="space-y-4"
          submitLabel={po.create}
          pendingLabel={t.common.pending}
        >
          <div className="grid gap-4 sm:grid-cols-2">
            <SelectField
              label={p.partnerLabel}
              name="partner_id"
              id="bon-commande-fournisseur"
              required
              options={[
                { value: "", label: p.partnerPlaceholder },
                ...partners.map((partner) => ({ value: partner.id, label: partner.name })),
              ]}
            />
            <Field label={po.reference} name="reference" id="bon-commande-reference" maxLength={100} />
            <Field label={po.orderDate} name="order_date" id="bon-commande-date" type="date" />
            <Field label={po.expectedOn} name="expected_on" id="bon-commande-livraison" type="date" />
            {budgetOptions.length > 0 ? (
              <SelectField
                label={po.budget}
                name="budget_id"
                id="bon-commande-budget"
                hint={po.budgetHint}
                options={[{ value: "", label: po.budgetNone }, ...budgetOptions]}
              />
            ) : null}
          </div>
          {DOCUMENT_LINE_SLOTS.map((slot) => (
            <fieldset key={slot} className="grid gap-3 rounded-md border p-3 sm:grid-cols-6">
              <legend className="text-muted-foreground px-1 text-xs">
                {p.lineTitle} {slot}
              </legend>
              <div className="sm:col-span-2">
                <Field label={p.lineLabel} name={`label_${slot}`} id={`bon-commande-libelle-${slot}`} />
              </div>
              <Field label={p.lineQty} name={`qty_${slot}`} id={`bon-commande-quantite-${slot}`} type="number" step="0.001" min="0.001" />
              <Field label={p.linePrice} name={`price_${slot}`} id={`bon-commande-prix-${slot}`} type="number" min="0" />
              <Field label={p.lineDiscount} name={`discount_${slot}`} id={`bon-commande-remise-${slot}`} type="number" min="0" max="100" step="0.01" />
              <SelectField
                label={p.lineTax}
                name={`tax_mode_${slot}`}
                id={`bon-commande-tva-mode-${slot}`}
                options={[
                  { value: "rate", label: p.lineTaxRate },
                  { value: "exempt", label: p.lineTaxExempt },
                ]}
              />
              <div className="sm:col-span-2">
                <SelectField
                  label={p.lineTaxRateChoice}
                  name={`tax_rate_${slot}`}
                  id={`bon-commande-tva-taux-${slot}`}
                  options={[{ value: "", label: p.lineTaxNone }, ...rateOptions]}
                />
              </div>
              <div className="sm:col-span-3">
                <Field label={p.lineTaxReason} name={`tax_reason_${slot}`} id={`bon-commande-tva-motif-${slot}`} />
              </div>
            </fieldset>
          ))}
          <Field label={po.notes} name="notes" id="bon-commande-notes" maxLength={2000} />
          <p className="text-muted-foreground text-xs">{po.createHint}</p>
        </ActionForm>
      </CardContent>
    </Card>
  );
}
