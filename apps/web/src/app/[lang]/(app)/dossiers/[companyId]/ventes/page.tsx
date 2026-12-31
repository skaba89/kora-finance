import type { Metadata } from "next";
import Link from "next/link";

import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/components/sales/types";

import { PageHeader } from "@/components/page-header";
import { AiSalesBox } from "@/components/sales/ai-sales-box";
import { activeRateOptions, SALES_KINDS, SALES_STATUSES } from "@/components/sales/labels";
import { SalesAgingCard } from "@/components/sales/sales-aging-card";
import { SalesKpisCard } from "@/components/sales/sales-kpis-card";
import { SalesScheduleCard } from "@/components/sales/sales-schedule-card";
import {
  SalesCreateDocumentCard,
  SalesEmailFormCard,
} from "@/components/sales/sales-document-forms";
import { SalesDocumentsTable } from "@/components/sales/sales-documents-table";
import { SalesFilters } from "@/components/sales/sales-filters";
import {
  SalesDepositFormCard,
  SalesPaymentFormCard,
} from "@/components/sales/sales-payment-forms";
import { SalesPaymentsTable } from "@/components/sales/sales-payments-table";
import {
  SalesAiDraftsCard,
  SalesOverdueCard,
  SalesReminderPolicyCard,
  SalesRemindersHistoryCard,
} from "@/components/sales/sales-reminders";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  can,
  getAiEngine,
  getAiReminderDrafts,
  getAiSalesDraft,
  getAiSalesDrafts,
  getCompany,
  getModuleCapabilities,
  getPartners,
  getSalesAging,
  getSalesDocuments,
  getSalesKpis,
  getSalesOverdue,
  getSalesPayments,
  getSalesReminderPolicy,
  getSalesReminders,
  getSalesSchedules,
  getActiveAccounts,
  getTaxRates,
} from "@/lib/dal";
import { lineAccountOptions } from "@/lib/document-lines";
import { getDictionary } from "@/lib/i18n/server";
import type { Locale } from "@/lib/i18n/config";
import { UUID } from "@/lib/payloads";
import { salesPrefill } from "@/lib/sales-prefill";
import { interpolate } from "@/lib/i18n/interpolate";
import { tablePreferences, tableRange } from "@/lib/table-preferences";

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getDictionary();
  return { title: t.sales.title };
}

type ViewProps = { companyId: string; t: Dictionary; manage: boolean };
type DocumentParams = Awaited<PageProps<"/[lang]/dossiers/[companyId]/ventes">["searchParams"]>;

async function DocumentsView({ companyId, t, manage, canPost, query }: ViewProps & {
  canPost: boolean; query: DocumentParams;
}) {
  const { kind, statut } = query;
  const kindParam = SALES_KINDS.find((value) => value === kind);
  const statusParam = SALES_STATUSES.find((value) => value === statut);
  const { size, page, offset, density } = tablePreferences({ taille: "100", ...query });
  const base = `/dossiers/${companyId}/ventes`;
  const pageHref = (target: number) => `${base}?${new URLSearchParams({ ...(kindParam ? { kind: kindParam } : {}), ...(statusParam ? { statut: statusParam } : {}), taille: String(size), densite: density, page: String(target) })}`;
  const [documents, partners] = await Promise.all([
    getSalesDocuments(companyId, { kind: kindParam, status: statusParam, limit: size, offset }),
    getPartners(companyId, { limit: 200, offset: 0 }),
  ]);
  const partnerNames = new Map(partners.items.map((p) => [p.id, p.name]));
  const range = tableRange(documents.total, offset, documents.items.length, size);

  return (
    <>
      <SalesFilters t={t} kindParam={kindParam} statusParam={statusParam} size={size} density={density} resetHref={base} />
      <Card>
        <CardHeader><CardTitle>{t.sales.listTitle}</CardTitle></CardHeader>
        <CardContent>
          {documents.items.length ? (
            <SalesDocumentsTable companyId={companyId} documents={documents} partnerNames={partnerNames}
              manage={manage} canPost={canPost} t={t} density={density} />
          ) : (
            <p className="text-muted-foreground text-sm">
              {kindParam || statusParam || !manage ? t.sales.noMatchingDocuments : t.sales.empty}
            </p>
          )}
          <nav aria-label={t.table.pagination} className="mt-4 flex flex-wrap items-center justify-between gap-3 text-sm">
            <span className="text-muted-foreground">{interpolate(t.common.pageRange, { from: range.from, to: range.to, total: documents.total })}</span>
            <div className="flex gap-2">
              {page > 1 && <Button asChild variant="outline"><Link href={pageHref(Math.min(page - 1, range.lastPage))}>{t.common.previous}</Link></Button>}
              {page < range.lastPage && <Button asChild variant="outline"><Link href={pageHref(page + 1)}>{t.common.next}</Link></Button>}
            </div>
          </nav>
        </CardContent>
      </Card>
      {manage && <SalesEmailFormCard companyId={companyId} documents={documents} t={t} />}
    </>
  );
}

/** Encaissements : `sales:collect` (dirigeant, comptable, commercial, caissier), distinct de
 * la création des documents (`sales:manage`). */
async function PaymentsView({ companyId, t, collect, canPost }: Omit<ViewProps, "manage"> & { collect: boolean; canPost: boolean }) {
  const [payments, documents, partners] = await Promise.all([
    getSalesPayments(companyId, { limit: 50, offset: 0 }),
    getSalesDocuments(companyId, { limit: 100, offset: 0 }),
    collect ? getPartners(companyId, { active: true, limit: 200, offset: 0 }) : null,
  ]);
  return (
    <>
      {collect && <SalesPaymentFormCard companyId={companyId} documents={documents} t={t} />}
      {partners && <SalesDepositFormCard companyId={companyId} partners={partners} t={t} />}
      <Card className="mt-6">
        <CardHeader><CardTitle>{t.sales.paymentsTitle}</CardTitle></CardHeader>
        <CardContent>
          {payments.items.length ? (
            <SalesPaymentsTable companyId={companyId} payments={payments} documents={documents}
              t={t} collect={collect} canPost={canPost} />
          ) : <p className="text-muted-foreground text-sm">{t.sales.paymentsEmpty}</p>}
        </CardContent>
      </Card>
    </>
  );
}

async function CollectionView({ companyId, t, manage, currency, aiEnabled }: ViewProps & { currency: string; aiEnabled: boolean }) {
  const [documents, overdue, kpis, schedules, aging, reminders, policy, aiDrafts] = await Promise.all([
    getSalesDocuments(companyId, { limit: 100, offset: 0 }),
    getSalesOverdue(companyId), getSalesKpis(companyId), getSalesSchedules(companyId),
    getSalesAging(companyId), getSalesReminders(companyId, { limit: 50, offset: 0 }),
    getSalesReminderPolicy(companyId), aiEnabled ? getAiReminderDrafts(companyId) : [],
  ]);
  return (
    <>
      <SalesOverdueCard companyId={companyId} overdue={overdue} t={t} manage={manage} />
      {aiDrafts.length > 0 && <SalesAiDraftsCard companyId={companyId} drafts={aiDrafts} t={t} manage={manage} />}
      <SalesKpisCard kpis={kpis} currency={currency} t={t} />
      <SalesScheduleCard companyId={companyId} documents={documents} schedules={schedules} t={t} manage={manage} />
      <SalesAgingCard companyId={companyId} aging={aging} currency={currency} t={t} />
      <SalesRemindersHistoryCard companyId={companyId} reminders={reminders} documents={documents} t={t} manage={manage} />
      <SalesReminderPolicyCard companyId={companyId} policy={policy} t={t} manage={manage} />
    </>
  );
}

/** Facture ou devis depuis une phrase (7H) : encart proposé à qui peut créer un
 * document de vente ; module IA du dossier et moteur du serveur requis (sinon message). */
async function AiSalesView({ companyId, t, currency, locale, aiEnabled }: {
  companyId: string; t: Dictionary; currency: string; locale: Locale; aiEnabled: boolean;
}) {
  const engine = aiEnabled ? await getAiEngine() : "disabled";
  const drafts = aiEnabled && engine !== "disabled" ? await getAiSalesDrafts(companyId) : [];
  return <AiSalesBox companyId={companyId} moduleOn={aiEnabled} engine={engine} drafts={drafts} currency={currency} locale={locale} t={t} />;
}

async function CreateView({ companyId, t, proposition }: { companyId: string; t: Dictionary; proposition?: string }) {
  const [partners, rates, accounts, draft] = await Promise.all([
    getPartners(companyId, { active: true, limit: 200, offset: 0 }), getTaxRates(companyId),
    getActiveAccounts(companyId),
    proposition && UUID.test(proposition) ? getAiSalesDraft(companyId, proposition) : null,
  ]);
  const prefill = draft?.result
    ? salesPrefill(draft.result, partners.items.map((partner) => partner.id))
    : undefined;
  if (partners.total === 0) {
    return (
      <Card>
        <CardHeader><CardTitle>{t.sales.createTitle}</CardTitle></CardHeader>
        <CardContent>
          <p className="mb-3 text-sm">{t.sales.firstPartnerHint}</p>
          <Button asChild variant="outline">
            <Link href={`/dossiers/${companyId}/tiers#fiche-tiers`}>{t.sales.openPartners}</Link>
          </Button>
        </CardContent>
      </Card>
    );
  }
  return <SalesCreateDocumentCard companyId={companyId} partners={partners} rateOptions={activeRateOptions(rates)} accountOptions={lineAccountOptions(accounts, ["7"])} prefill={prefill} t={t} />;
}

export default async function SalesPage({ params, searchParams }: PageProps<"/[lang]/dossiers/[companyId]/ventes">) {
  const { companyId } = await params;
  const [query, { t, locale }, company, capabilities] = await Promise.all([searchParams, getDictionary(), getCompany(companyId), getModuleCapabilities(companyId)]);
  const manage = can(company, "sales:manage");
  const collect = can(company, "sales:collect");
  const canCreate = manage && capabilities.some(row => row.module === "sales" && row.configured_status === "enabled");
  const canPost = can(company, "entries:post");
  const aiEnabled = capabilities.some(row => row.module === "ai" && row.configured_status === "enabled");
  const base = `/dossiers/${companyId}/ventes`;
  const sections = [
    { id: "documents", label: t.sales.listTitle, href: base },
    { id: "encaissements", label: t.sales.paymentsView, href: `${base}?vue=encaissements` },
    { id: "recouvrement", label: t.sales.collectionView, href: `${base}?vue=recouvrement` },
  ];
  const selected = query.vue === "nouveau" && canCreate ? "nouveau"
    : sections.find((section) => section.id === query.vue)?.id ?? "documents";

  return (
    <>
      <PageHeader title={t.sales.title} subtitle={t.sales.subtitle} actions={canCreate && selected !== "nouveau" ? (
        <Button asChild className="min-h-11 self-start">
          <Link href={`${base}?vue=nouveau`}>{t.sales.createInvoice}</Link>
        </Button>
      ) : undefined} />
      <nav aria-label={t.sales.title} className="mb-5 flex flex-wrap gap-2 rounded-xl border bg-card p-2">
        {sections.map(({ id, href, label }) => (
          <Link key={id} href={href} aria-current={id === selected ? "page" : undefined}
            className="text-muted-foreground hover:bg-accent hover:text-foreground aria-[current=page]:bg-primary/10 aria-[current=page]:text-primary inline-flex min-h-11 items-center rounded-lg px-3 text-sm font-medium">
            {label}
          </Link>
        ))}
      </nav>
      <p className="text-muted-foreground mb-4 max-w-prose text-sm">{t.sales.noPostingNotice}</p>
      {selected === "documents" && canCreate && (
        <AiSalesView companyId={companyId} currency={company.company.currency} locale={locale} aiEnabled={aiEnabled} t={t} />
      )}
      {selected === "documents" && <DocumentsView companyId={companyId} query={query} manage={manage} canPost={canPost} t={t} />}
      {selected === "encaissements" && <PaymentsView companyId={companyId} collect={collect} canPost={canPost} t={t} />}
      {selected === "recouvrement" && <CollectionView companyId={companyId} currency={company.company.currency} manage={manage} aiEnabled={aiEnabled} t={t} />}
      {selected === "nouveau" && (
        <CreateView companyId={companyId} t={t} proposition={typeof query.proposition === "string" ? query.proposition : undefined} />
      )}
    </>
  );
}
