import { randomUUID } from "node:crypto";

import { AlertTriangle, Banknote, CalendarClock, Repeat, Users, Wallet } from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { PlatformMfaNotice } from "@/components/admin/platform-mfa-notice";
import { PrepareBillingReminder } from "@/components/billing/prepare-reminder";
import { ActionForm } from "@/components/forms/action-form";
import { KpiCard } from "@/components/kpi-card";
import { PageHeader, PageSkeleton } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  cancelSubscriptionInvoiceAction,
  createSubscriptionInvoiceAction,
  recordSubscriptionPaymentAction,
} from "@/lib/actions/billing";
import { api, readOrForbidden } from "@/lib/api/server";
import { getCurrentUser } from "@/lib/dal";
import { formatDate, formatMoney, formatRate } from "@/lib/format";
import { getDictionary } from "@/lib/i18n/server";

type Query = PageProps<"/[lang]/administration/facturation">["searchParams"];

const PAGE_SIZE = 50;
const STATUSES = ["ISSUED", "PARTIALLY_PAID", "OVERDUE", "PAID", "CANCELLED"] as const;
type InvoiceStatus = (typeof STATUSES)[number];
const STATUS_LABELS: Record<InvoiceStatus, [string, string]> = {
  ISSUED: ["Émise", "Issued"],
  PARTIALLY_PAID: ["Partiellement payée", "Partially paid"],
  OVERDUE: ["Impayée échue", "Overdue"],
  PAID: ["Payée", "Paid"],
  CANCELLED: ["Annulée", "Cancelled"],
};
const METHODS: [string, string, string][] = [
  ["BANK_TRANSFER", "Virement bancaire", "Bank transfer"],
  ["MOBILE_MONEY", "Mobile Money", "Mobile Money"],
  ["CHEQUE", "Chèque", "Cheque"],
  ["CASH", "Espèces", "Cash"],
];
const INPUT = "min-h-10 rounded-md border bg-background px-3";

async function Billing({ searchParams }: { searchParams: Query }) {
  const [user, { t, locale }, query] = await Promise.all([getCurrentUser(), getDictionary(), searchParams]);
  if (!user.is_platform_admin) notFound();
  const en = locale === "en";
  const label = (fr: string, english: string) => (en ? english : fr);
  const offset = typeof query.debut === "string" && /^\d{1,8}$/.test(query.debut) ? Number(query.debut) : 0;
  const status = STATUSES.find((value) => value === query.statut);
  const base = `/${locale}/administration/facturation`;
  const client = await api();
  const title = label("Facturation des abonnements", "Subscription billing");

  const [metrics, page, clients] = await Promise.all([
    readOrForbidden(client.GET("/api/v1/platform/billing/metrics", {})),
    readOrForbidden(client.GET("/api/v1/platform/billing/invoices", {
      params: { query: { limit: PAGE_SIZE, offset, ...(status ? { status } : {}) } },
    })),
    readOrForbidden(client.GET("/api/v1/platform/module-clients", { params: { query: { limit: 200, offset: 0 } } })),
  ]);
  if (metrics === null || page === null || clients === null) {
    return (
      <main id="main-content" tabIndex={-1}>
        <PageHeader title={title} />
        <PlatformMfaNotice refused locale={locale} />
      </main>
    );
  }
  const money = (value: string) => formatMoney(BigInt(value), "GNF", locale);
  const statusText = (value: InvoiceStatus) => label(...STATUS_LABELS[value]);
  const count = (value: InvoiceStatus) => metrics.counts.find((c) => c.status === value)?.count ?? 0;
  const filterHref = (value?: InvoiceStatus) => (value ? `${base}?statut=${value}` : base);
  const pageHref = (start: number) => `${base}?${status ? `statut=${status}&` : ""}debut=${start}`;
  const today = metrics.as_of;

  return (
    <main id="main-content" tabIndex={-1}>
      <PageHeader
        title={title}
        subtitle={label(
          "Factures DSIG aux dossiers clients. Paiements saisis après réception : aucun paiement en ligne.",
          "DSIG invoices to client companies. Payments recorded after receipt: no online payment.",
        )}
      />
      <section aria-label={label("Indicateurs", "Metrics")} className="mb-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <KpiCard primary icon={Repeat} label={label("MRR facturé (HT)", "Billed MRR (excl. tax)")} value={money(metrics.mrr)}
          hint={label(`ARR : ${money(metrics.arr)} — factures couvrant le ${formatDate(today, locale)}`, `ARR: ${money(metrics.arr)} — invoices covering ${formatDate(today, locale)}`)} />
        <KpiCard icon={Users} label={label("Clients facturés actifs", "Active billed clients")} value={String(metrics.active_clients)} />
        <KpiCard icon={Wallet} label={label("Encours (TTC)", "Outstanding (incl. tax)")} value={money(metrics.outstanding)} />
        <KpiCard icon={AlertTriangle} negative={metrics.overdue_count > 0} label={label("Impayés échus", "Overdue")}
          value={money(metrics.overdue_amount)}
          hint={label(`${metrics.overdue_count} facture(s) échue(s)`, `${metrics.overdue_count} overdue invoice(s)`)}
          href={filterHref("OVERDUE")} />
        <KpiCard icon={Banknote} label={label("Encaissé ce mois", "Collected this month")} value={money(metrics.collected_month)} />
        <KpiCard icon={CalendarClock} label={label("Factures en attente", "Open invoices")}
          value={String(count("ISSUED") + count("PARTIALLY_PAID"))} />
      </section>

      <Card className="mb-6">
        <CardHeader><CardTitle>{label("Nouvelle facture d'abonnement", "New subscription invoice")}</CardTitle></CardHeader>
        <CardContent>
          {clients.items.length === 0 ? (
            <p className="text-muted-foreground text-sm">{label("Aucun dossier client à facturer.", "No client company to invoice.")}</p>
          ) : (
            <ActionForm action={createSubscriptionInvoiceAction} submitLabel={label("Émettre la facture", "Issue invoice")}
              pendingLabel={t.common.pending} resetOnSuccess className="grid gap-3 sm:grid-cols-2">
              <label className="grid gap-1.5 sm:col-span-2">
                <span>{label("Dossier client", "Client company")}</span>
                <select name="company_id" required className={INPUT}>
                  {clients.items.map((c) => <option key={c.id} value={c.id}>{c.legal_name}</option>)}
                </select>
              </label>
              <label className="grid gap-1.5 sm:col-span-2">
                <span>{label("Libellé", "Label")}</span>
                <input name="label" required maxLength={200} className={INPUT} placeholder={label("Abonnement Kora Finance — offre", "Kora Finance subscription — plan")} />
              </label>
              <label className="grid gap-1.5"><span>{label("Début de période", "Period start")}</span>
                <input type="date" name="period_start" required defaultValue={today.slice(0, 8) + "01"} className={INPUT} /></label>
              <label className="grid gap-1.5"><span>{label("Durée (mois)", "Duration (months)")}</span>
                <input type="number" name="period_months" required min={1} max={36} defaultValue={1} className={INPUT} /></label>
              <label className="grid gap-1.5"><span>{label("Date d'émission", "Issue date")}</span>
                <input type="date" name="issue_date" required defaultValue={today} className={INPUT} /></label>
              <label className="grid gap-1.5"><span>{label("Échéance", "Due date")}</span>
                <input type="date" name="due_date" required defaultValue={today} className={INPUT} /></label>
              <label className="grid gap-1.5"><span>{label("Montant HT (GNF)", "Amount excl. tax (GNF)")}</span>
                <input name="amount_ht" required inputMode="numeric" className={INPUT} /></label>
              <label className="grid gap-1.5"><span>{label("Taux de TVA (%) — à saisir explicitement", "VAT rate (%) — enter explicitly")}</span>
                <input name="vat_rate" required inputMode="decimal" className={INPUT} placeholder="0" /></label>
            </ActionForm>
          )}
          <p className="text-muted-foreground mt-3 text-xs">
            {label(
              "Aucun taux par défaut : le régime de TVA de DSIG reste à confirmer. Les prix sont fixés au cas par cas (décision D4).",
              "No default rate: DSIG's VAT status is still to be confirmed. Prices are set per client (decision D4).",
            )}
          </p>
        </CardContent>
      </Card>

      <nav aria-label={label("Filtrer par état", "Filter by status")} className="mb-4 flex flex-wrap gap-2">
        {[undefined, ...STATUSES].map((value) => (
          <Link key={value ?? "all"} href={filterHref(value)} aria-current={value === status ? "page" : undefined}
            className="rounded-full border px-3 py-1 text-sm aria-[current=page]:bg-primary aria-[current=page]:text-primary-foreground">
            {value ? `${statusText(value)} (${count(value)})` : label("Toutes", "All")}
          </Link>
        ))}
      </nav>

      {page.items.length === 0 ? (
        <p className="text-muted-foreground">{label("Aucune facture pour ce filtre.", "No invoice for this filter.")}</p>
      ) : (
        <ul className="grid gap-4" aria-label={label("Factures", "Invoices")}>
          {page.items.map((invoice) => {
            const open = invoice.status !== "PAID" && invoice.status !== "CANCELLED";
            return (
              <li key={invoice.id}>
                <Card>
                  <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-2">
                    <CardTitle className="text-base">{invoice.number} — {invoice.company_name}</CardTitle>
                    <Badge variant={invoice.status === "OVERDUE" ? "destructive" : invoice.status === "PAID" ? "secondary" : "default"}>
                      {statusText(invoice.status)}
                    </Badge>
                  </CardHeader>
                  <CardContent className="grid gap-3 text-sm">
                    <p>{invoice.label}</p>
                    <dl className="grid gap-x-6 gap-y-1 sm:grid-cols-2">
                      <div><dt className="text-muted-foreground inline">{label("Période", "Period")} : </dt><dd className="inline">{formatDate(invoice.period_start, locale)} → {formatDate(invoice.period_end, locale)} ({invoice.period_months} {label("mois", "mo.")})</dd></div>
                      <div><dt className="text-muted-foreground inline">{label("Échéance", "Due")} : </dt><dd className="inline">{formatDate(invoice.due_date, locale)}</dd></div>
                      <div><dt className="text-muted-foreground inline">HT : </dt><dd className="inline tabular-nums">{money(invoice.amount_ht)}</dd></div>
                      <div><dt className="text-muted-foreground inline">{label("TVA", "VAT")} ({formatRate(invoice.vat_rate_bp, locale)}) : </dt><dd className="inline tabular-nums">{money(invoice.vat_amount)}</dd></div>
                      <div><dt className="text-muted-foreground inline">TTC : </dt><dd className="inline tabular-nums">{money(invoice.amount_ttc)}</dd></div>
                      <div><dt className="text-muted-foreground inline">{label("Reste dû", "Remaining")} : </dt><dd className="inline font-medium tabular-nums">{money(invoice.remaining)}</dd></div>
                    </dl>
                    {invoice.cancel_reason ? <p className="rounded-md bg-muted p-3">{label("Motif d'annulation", "Cancellation reason")} : {invoice.cancel_reason}</p> : null}
                    <p className="flex flex-wrap items-center gap-4">
                      <a className="underline" href={`/administration/facturation/factures/${invoice.id}/pdf`}>{label("Facture PDF", "Invoice PDF")}</a>
                      {invoice.status === "OVERDUE" ? (
                        <PrepareBillingReminder
                          companyName={invoice.company_name}
                          invoiceNumber={invoice.number}
                          dueDate={invoice.due_date}
                          remaining={invoice.remaining}
                          currency={invoice.currency}
                          locale={locale}
                        />
                      ) : null}
                    </p>
                    {invoice.paid_amount !== "0" ? <InvoicePayments invoiceId={invoice.id} locale={locale} /> : null}
                    {open ? (
                      <details className="rounded-md border p-3">
                        <summary className="cursor-pointer font-medium">{label("Saisir un paiement reçu", "Record a received payment")}</summary>
                        <ActionForm action={recordSubscriptionPaymentAction.bind(null, invoice.id, randomUUID())}
                          submitLabel={label("Enregistrer le paiement", "Record payment")} pendingLabel={t.common.pending}
                          className="mt-3 grid gap-3 sm:grid-cols-2">
                          <label className="grid gap-1.5"><span>{label("Montant (GNF)", "Amount (GNF)")}</span>
                            <input name="amount" required inputMode="numeric" defaultValue={invoice.remaining} className={INPUT} /></label>
                          <label className="grid gap-1.5"><span>{label("Mode", "Method")}</span>
                            <select name="method" required className={INPUT}>
                              {METHODS.map(([value, fr, english]) => <option key={value} value={value}>{label(fr, english)}</option>)}
                            </select></label>
                          <label className="grid gap-1.5"><span>{label("Référence (obligatoire hors espèces)", "Reference (required except cash)")}</span>
                            <input name="reference" maxLength={80} className={INPUT} /></label>
                          <label className="grid gap-1.5"><span>{label("Reçu le", "Received on")}</span>
                            <input type="date" name="received_on" required defaultValue={today} max={today} className={INPUT} /></label>
                        </ActionForm>
                      </details>
                    ) : null}
                    {open && invoice.paid_amount === "0" ? (
                      <details className="rounded-md border p-3">
                        <summary className="cursor-pointer font-medium">{label("Annuler la facture", "Cancel invoice")}</summary>
                        <ActionForm action={cancelSubscriptionInvoiceAction.bind(null, invoice.id)}
                          submitLabel={label("Confirmer l'annulation", "Confirm cancellation")} pendingLabel={t.common.pending}
                          variant="destructive" className="mt-3 grid gap-3">
                          <label className="grid gap-1.5"><span>{label("Motif (10 caractères minimum)", "Reason (10 characters minimum)")}</span>
                            <input name="reason" required minLength={10} maxLength={500} className={INPUT} /></label>
                        </ActionForm>
                      </details>
                    ) : null}
                  </CardContent>
                </Card>
              </li>
            );
          })}
        </ul>
      )}
      <nav aria-label={t.table.pagination} className="mt-6 flex items-center justify-between gap-4 text-sm">
        <span>{t.common.pageRange.replace("{from}", String(page.total === 0 ? 0 : offset + 1)).replace("{to}", String(offset + page.items.length)).replace("{total}", String(page.total))}</span>
        <span className="flex gap-4">
          {offset > 0 ? <Link className="underline" href={pageHref(Math.max(offset - PAGE_SIZE, 0))}>{label("Précédent", "Previous")}</Link> : null}
          {offset + page.items.length < page.total ? <Link className="underline" href={pageHref(offset + PAGE_SIZE)}>{label("Suivant", "Next")}</Link> : null}
        </span>
      </nav>
    </main>
  );
}

/** Reçus d'une facture : lus seulement pour les factures affichées. */
async function InvoicePayments({ invoiceId, locale }: { invoiceId: string; locale: "fr" | "en" }) {
  const detail = await readOrForbidden((await api()).GET("/api/v1/platform/billing/invoices/{invoice_id}", {
    params: { path: { invoice_id: invoiceId } },
  }));
  if (detail === null || detail.payments.length === 0) return null;
  const label = (fr: string, english: string) => (locale === "en" ? english : fr);
  return (
    <ul className="grid gap-1" aria-label={label("Paiements reçus", "Received payments")}>
      {detail.payments.map((p) => (
        <li key={p.id} className="flex flex-wrap gap-x-3">
          <span className="font-medium">{p.receipt_number}</span>
          <span>{formatDate(p.received_on, locale)}</span>
          <span className="tabular-nums">{formatMoney(BigInt(p.amount), "GNF", locale)}</span>
          {p.reference ? <span className="text-muted-foreground">{p.reference}</span> : null}
          <a className="underline" href={`/administration/facturation/recus/${p.id}/pdf`}>{label("Reçu PDF", "Receipt PDF")}</a>
        </li>
      ))}
    </ul>
  );
}

export default function BillingPage({ searchParams }: { searchParams: Query }) {
  return <Suspense fallback={<PageSkeleton />}><Billing searchParams={searchParams} /></Suspense>;
}
