import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { ArrowDownLeft, ArrowUpRight, Banknote, CircleCheck, CircleDashed, ClipboardPlus, FilePlus2, ReceiptText, Wallet, WifiOff, type LucideIcon } from "lucide-react";

import { CockpitBanner } from "@/components/dashboard/cockpit-banner";
import { CockpitKpis, type CockpitKpiValues } from "@/components/dashboard/cockpit-kpis";
import { ModuleCenter } from "@/components/dashboard/module-center";
import { MonthlyChart } from "@/components/dashboard/monthly-chart";
import { SteeringPanel } from "@/components/dashboard/steering-panel";
import { PageHeader } from "@/components/page-header";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { components } from "@/lib/api/schema";
import { api } from "@/lib/api/server";
import { cockpitHas, selectCockpit } from "@/lib/cockpit";
import {
  can,
  getCompany,
  getCurrentUser,
  getDashboard,
  getEntries,
  getFiscalYears,
  getMembers,
  getModuleCapabilities,
  getTaxRates,
} from "@/lib/dal";
import { formatDate, formatMoney } from "@/lib/format";
import { interpolate } from "@/lib/i18n/interpolate";
import { getDictionary } from "@/lib/i18n/server";
import { overMonthlyBudget, steeringItems } from "@/lib/steering";
import { cn } from "@/lib/utils";

type Operation = components["schemas"]["Operation"];

const QUICK: { operation: Operation; icon: LucideIcon }[] = [
  { operation: "VENTE_COMPTANT", icon: ArrowDownLeft },
  { operation: "ACHAT_COMPTANT", icon: ArrowUpRight },
  { operation: "FACTURE_CLIENT", icon: FilePlus2 },
  { operation: "ENCAISSEMENT_CLIENT", icon: Banknote },
  { operation: "FACTURE_FOURNISSEUR", icon: ReceiptText },
  { operation: "PAIEMENT_FOURNISSEUR", icon: Wallet },
];

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getDictionary();
  return { title: t.dashboard.title };
}

/** Pilotage (L13) : lectures indépendantes ; une source indisponible masque son seul indicateur. */
async function Steering({ companyId, fiscalYearId, base, currency, locale, capabilities, canPurchases, canSales, canEntries }: {
  companyId: string; fiscalYearId: string; base: string; currency: string; locale: "fr" | "en";
  capabilities: Awaited<ReturnType<typeof getModuleCapabilities>>;
  canPurchases: boolean;
  canSales: boolean;
  canEntries: boolean;
}) {
  const enabled = (module: string) => capabilities.some(row => row.module === module && row.configured_status === "enabled");
  const client = await api();
  const path = { company_id: companyId };
  const [budgets, monthly, pending, total, assets, commitments, collections, payables, indicators] = await Promise.all([
    client.GET("/api/v1/companies/{company_id}/budget-actuals", { params: { path, query: { fiscal_year_id: fiscalYearId } } }),
    client.GET("/api/v1/companies/{company_id}/budget-actuals/monthly", { params: { path, query: { fiscal_year_id: fiscalYearId } } }),
    enabled("analytics") ? client.GET("/api/v1/companies/{company_id}/analytics/lines", { params: { path, query: { fiscal_year_id: fiscalYearId, pending_only: true, limit: 1 } } }) : null,
    enabled("analytics") ? client.GET("/api/v1/companies/{company_id}/analytics/lines", { params: { path, query: { fiscal_year_id: fiscalYearId, limit: 1 } } }) : null,
    enabled("assets") ? client.GET("/api/v1/companies/{company_id}/fixed-assets/summary", { params: { path } }) : null,
    // L08 : engagements des bons de commande (L04), réservés aux lecteurs des achats.
    canPurchases ? client.GET("/api/v1/companies/{company_id}/purchase-budget-commitments", { params: { path, query: { fiscal_year_id: fiscalYearId } } }) : null,
    // F05 : recouvrement (B-4), réservé aux lecteurs des ventes, module actif.
    canSales && enabled("sales") ? client.GET("/api/v1/companies/{company_id}/receivables/kpis", { params: { path } }) : null,
    // F05b : dettes fournisseurs (DPO), réservées aux lecteurs des achats, module actif.
    // Montants en chaînes (Money) : aucune perte de précision possible.
    canPurchases && enabled("purchases") ? client.GET("/api/v1/companies/{company_id}/payables/kpis", { params: { path } }) : null,
    // F05d : marge commerciale et BFR, postes des états financiers (lecteurs des écritures).
    canEntries ? client.GET("/api/v1/companies/{company_id}/financial-statements/indicators", { params: { path, query: { fiscal_year_id: fiscalYearId } } }) : null,
  ]);
  const own = assets?.data?.find(row => row.currency === currency);
  // R-13-4 : cette route renvoie encore des montants en nombres JSON. Au-delà de 2^53
  // la valeur reçue n'est plus exacte : l'indicateur est alors masqué, jamais faux.
  const kpis = collections?.data;
  const exact = kpis && [kpis.outstanding_ttc, kpis.overdue_ttc, kpis.billed_ttc].every(Number.isSafeInteger) ? kpis : null;
  const items = steeringItems({
    base,
    english: locale === "en",
    budgets: budgets.data ?? null,
    // L13b : mois courant en UTC (Guinée : UTC+0) ; lecture en échec → aucune alerte mensuelle.
    overMonth: overMonthlyBudget(monthly.data ?? null, new Date().toISOString().slice(0, 7)),
    commitments: commitments?.data
      ? { items: commitments.data.items, budgetAlertBp: commitments.data.budget_alert_bp, format: amount => formatMoney(amount, currency, locale) }
      : null,
    collections: exact
      ? {
        dsoDays: exact.dso_days,
        lookbackDays: exact.lookback_days,
        outstanding: String(exact.outstanding_ttc),
        overdue: String(exact.overdue_ttc),
        overdueShareBp: exact.overdue_share_bp,
        billed: String(exact.billed_ttc),
        format: amount => formatMoney(amount, currency, locale),
      }
      : null,
    payables: payables?.data
      ? {
        dpoDays: payables.data.dpo_days,
        lookbackDays: payables.data.lookback_days,
        outstanding: payables.data.outstanding_ttc,
        overdue: payables.data.overdue_ttc,
        overdueShareBp: payables.data.overdue_share_bp,
        purchased: payables.data.purchased_ttc,
        format: amount => formatMoney(amount, currency, locale),
      }
      : null,
    indicators: indicators?.data
      ? {
        salesOfGoods: indicators.data.sales_of_goods,
        commercialMargin: indicators.data.commercial_margin,
        currentAssets: indicators.data.current_assets,
        currentLiabilities: indicators.data.current_liabilities,
        workingCapitalNeed: indicators.data.working_capital_need,
        complete: indicators.data.complete,
        format: amount => formatMoney(amount, currency, locale),
      }
      : null,
    analytics: pending?.data && total?.data ? { pending: pending.data.total, total: total.data.total } : null,
    assets: assets?.data ? { count: own?.count ?? 0, depreciableBase: formatMoney(BigInt(own?.depreciable_base ?? "0"), currency, locale) } : null,
  });
  return <SteeringPanel items={items} english={locale === "en"} />;
}

export default async function DashboardPage({ params }: PageProps<"/[lang]/dossiers/[companyId]">) {
  const { companyId } = await params;
  const [{ t, locale }, company, user, capabilities] = await Promise.all([getDictionary(), getCompany(companyId), getCurrentUser(), getModuleCapabilities(companyId)]);
  const salesEnabled = capabilities.some(row => row.module === "sales" && row.configured_status === "enabled");
  const cockpit = selectCockpit(company.role, company.permissions);
  const canRead = can(company, "entries:read");
  const [fiscalYears, taxRates, members, dashboard, recent] = await Promise.all([
    can(company, "fiscal_years:read") ? getFiscalYears(companyId) : Promise.resolve(null),
    can(company, "taxes:read") ? getTaxRates(companyId) : Promise.resolve(null),
    can(company, "members:read") ? getMembers(companyId) : Promise.resolve(null),
    canRead ? getDashboard(companyId) : Promise.resolve(null),
    canRead ? getEntries(companyId, { limit: 5, offset: 0 }) : Promise.resolve(null),
  ]);
  const d = t.dashboard;
  const base = `/dossiers/${companyId}`;
  const currency = company.company.currency;
  const money = (value: string) => formatMoney(BigInt(value), currency, locale);
  const english = locale === "en";
  const ratesToVerify = taxRates?.filter((r) => r.verified_at === null && r.valid_to === null).length ?? 0;

  const steps = [
    fiscalYears && { label: d.stepFiscalYear, done: fiscalYears.length > 0, href: `${base}/parametres/exercices` },
    taxRates && {
      label: ratesToVerify ? `${d.stepTaxes} — ${interpolate(d.stepTaxesPending, { count: ratesToVerify })}` : d.stepTaxes,
      done: ratesToVerify === 0,
      href: `${base}/parametres/taxes`,
    },
    members && {
      label: d.stepMembers,
      done: members.length > 1 || company.company.firm_id !== null,
      href: `${base}/parametres/utilisateurs`,
    },
    { label: d.stepMfa, done: user.mfa_enabled, href: "/compte/securite" },
  ].filter((step): step is { label: string; done: boolean; href: string } => Boolean(step));
  const setupPending = steps.some((s) => !s.done);
  const fy = dashboard?.fiscal_year ?? null;

  const kpiValues: CockpitKpiValues | null = dashboard && fy
    ? {
        treasury: {
          primary: true,
          label: d.treasury,
          value: money(dashboard.treasury_total),
          hint: d.treasuryHint,
          href: can(company, "treasury:read") ? `${base}/tresorerie` : undefined,
          negative: BigInt(dashboard.treasury_total) < 0n,
        },
        revenue: {
          label: `${d.revenue} — ${d.thisMonth}`,
          value: money(dashboard.month.revenue),
          hint: interpolate(d.yearToDate, { amount: money(dashboard.year_to_date.revenue) }),
        },
        expenses: {
          label: `${d.expenses} — ${d.thisMonth}`,
          value: money(dashboard.month.expenses),
          hint: interpolate(d.yearToDate, { amount: money(dashboard.year_to_date.expenses) }),
        },
        result: {
          label: d.result,
          value: money(dashboard.year_to_date.result),
          hint: d.resultHint,
          negative: BigInt(dashboard.year_to_date.result) < 0n,
          href: `${base}/etats-financiers`,
        },
        receivables: {
          label: d.receivables,
          value: money(dashboard.receivables),
          href: `${base}/lettrage`,
        },
        payables: {
          label: d.payables,
          value: money(dashboard.payables),
          href: `${base}/lettrage`,
        },
        netPosition: {
          label: english ? "Net trade position" : "Position nette clients / fournisseurs",
          value: money((BigInt(dashboard.receivables) - BigInt(dashboard.payables)).toString()),
          hint: english
            ? "Receivables less payables; excludes cash balances."
            : "Créances moins dettes fournisseurs ; hors soldes de caisse et de banque.",
          negative: BigInt(dashboard.receivables) < BigInt(dashboard.payables),
        },
      }
    : null;

  return (
    <>
      <PageHeader
        title={company.company.legal_name}
        actions={salesEnabled && can(company, "sales:manage") ? (
          <Button asChild className="min-h-11 self-start">
            <Link href={`${base}/ventes?vue=nouveau`}>{t.sales.createInvoice}</Link>
          </Button>
        ) : undefined}
        subtitle={
          fy && dashboard
            ? interpolate(d.asOf, {
                date: formatDate(dashboard.as_of, locale),
                start: formatDate(fy.start_date, locale),
                end: formatDate(fy.end_date, locale),
              })
            : d.title
        }
      />

      <div className="flex flex-col gap-6">
        <CockpitBanner profile={cockpit.profile} english={english} />

        {canRead && !fy ? (
          <Alert role="status">
            <AlertDescription>
              {d.noFiscalYear}{" "}
              <Link href={`${base}/parametres/exercices`} className="underline underline-offset-4">
                {d.createFiscalYear}
              </Link>
            </AlertDescription>
          </Alert>
        ) : null}

        {!canRead ? (
          <Alert role="status">
            <AlertDescription>
              {english
                ? "No financial indicators are available with your current permissions on this company."
                : "Aucun indicateur financier n'est disponible avec vos droits actuels sur ce dossier."}
            </AlertDescription>
          </Alert>
        ) : null}

        {dashboard && dashboard.drafts > 0 ? (
          <Alert role="status">
            <AlertDescription>
              {interpolate(d.drafts, { n: dashboard.drafts })}{" "}
              <Link href={`${base}/ecritures?statut=DRAFT`} className="underline underline-offset-4">
                {d.draftsLink}
              </Link>
            </AlertDescription>
          </Alert>
        ) : null}

        {kpiValues ? <CockpitKpis kpis={cockpit.kpis} values={kpiValues} label={d.title} /> : null}

        {cockpitHas(cockpit, "priorities") && dashboard ? (
          <Card data-cockpit-block="priorities">
            <CardHeader>
              <CardTitle className="text-base">{english ? "Accounting priorities" : "Priorités comptables"}</CardTitle>
              <p className="text-muted-foreground text-sm">{english ? "Review outstanding tasks before closing." : "Traitez les opérations en attente avant la clôture."}</p>
            </CardHeader>
            <CardContent className="grid gap-3 sm:grid-cols-2">
              <Link
                href={`${base}/ecritures?statut=DRAFT`}
                className="hover:bg-accent rounded-lg border p-3 outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
              >
                <p className="text-muted-foreground text-sm">{english ? "Draft entries" : "Écritures en brouillon"}</p>
                <p className="mt-1 text-xl font-semibold tabular-nums">{dashboard.drafts}</p>
              </Link>
              {taxRates !== null && (
                <Link
                  href={`${base}/parametres/taxes`}
                  className="hover:bg-accent rounded-lg border p-3 outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
                >
                  <p className="text-muted-foreground text-sm">{english ? "Tax rates to verify" : "Taux de taxes à vérifier"}</p>
                  <p className="mt-1 text-xl font-semibold tabular-nums">{ratesToVerify}</p>
                </Link>
              )}
            </CardContent>
          </Card>
        ) : null}

        {cockpitHas(cockpit, "steering") && fy ? (
          <Suspense fallback={null}>
            <Steering companyId={companyId} fiscalYearId={fy.id} base={base} currency={currency} locale={locale} capabilities={capabilities} canPurchases={can(company, "purchases:read")} canSales={can(company, "sales:read")} canEntries={can(company, "entries:read")} />
          </Suspense>
        ) : null}

        {cockpitHas(cockpit, "financialNav") ? (
          <section aria-label={english ? "Financial shortcuts" : "Accès financiers"} data-cockpit-block="financialNav" className="grid gap-3 sm:grid-cols-2">
            <Link
              href={`${base}/etats-financiers`}
              className="hover:bg-accent rounded-xl border p-4 outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
            >
              <h2 className="font-semibold">{english ? "Financial statements" : "États financiers"}</h2>
              <p className="text-muted-foreground mt-1 text-sm">{english ? "Review financial results and statements." : "Consultez les résultats et les états financiers."}</p>
            </Link>
            {can(company, "fiscal_years:read") && (
              <Link
                href={`${base}/budgets`}
                className="hover:bg-accent rounded-xl border p-4 outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
              >
                <h2 className="font-semibold">{english ? "Budget monitoring" : "Suivi budgétaire"}</h2>
                <p className="text-muted-foreground mt-1 text-sm">{english ? "Review budget consumption and alerts." : "Suivez la consommation des budgets et les alertes."}</p>
              </Link>
            )}
          </section>
        ) : null}

        {cockpitHas(cockpit, "modules") ? (
          <ModuleCenter base={base} capabilities={capabilities} allowed={permission => can(company, permission)} english={english} />
        ) : null}

        {cockpitHas(cockpit, "quickActions") ? (
          <section aria-labelledby="actions-rapides" data-cockpit-block="quickActions" className="flex flex-col gap-3">
            <h2 id="actions-rapides" className="text-base font-semibold tracking-tight">
              {d.quickTitle}
            </h2>
            <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
              {QUICK.map(({ operation: op, icon: Icon }) => (
                  <Link
                    key={op}
                    href={`${base}/saisie-guidee?operation=${op}`}
                    className="border-border bg-card hover:bg-accent flex min-h-12 min-w-0 items-center gap-3 rounded-lg border px-3 py-2 text-sm font-medium outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
                  >
                    <Icon aria-hidden className="text-primary size-4 shrink-0" />
                    {t.guided.operations[op].title}
                  </Link>
              ))}
              <Link
                href={`${base}/ecritures/nouvelle`}
                className="text-muted-foreground hover:bg-accent flex min-h-12 items-center gap-3 rounded-lg px-3 py-2 text-sm outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
              >
                <ClipboardPlus aria-hidden className="size-4 shrink-0" />
                {d.newEntry}
              </Link>
              <Link
                href={`${base}/hors-connexion`}
                className="text-muted-foreground hover:bg-accent flex min-h-12 items-center gap-3 rounded-lg px-3 py-2 text-sm outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
              >
                <WifiOff aria-hidden className="size-4 shrink-0" />
                {d.offline}
              </Link>
            </div>
          </section>
        ) : null}

        {cockpitHas(cockpit, "chart") && dashboard && fy ? (
          <div data-cockpit-block="chart" className="grid min-w-0 gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">{d.chartTitle}</CardTitle>
              </CardHeader>
              <CardContent>
                <MonthlyChart
                  points={dashboard.monthly}
                  currency={currency}
                  locale={locale}
                  labels={{ revenue: d.revenue, expenses: d.expenses, gap: d.chartGap, empty: d.chartEmpty, month: d.month, table: d.chartTable, title: d.chartTitle }}
                />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle className="text-base">{d.treasuryAccounts}</CardTitle>
              </CardHeader>
              <CardContent>
                {dashboard.treasury.length === 0 ? (
                  <p className="text-muted-foreground text-sm">{d.noTreasury}</p>
                ) : (
                  <ul className="flex flex-col gap-2 text-sm">
                    {dashboard.treasury.map((a) => (
                      <li key={a.account_id} className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 border-b pb-2 last:border-b-0 last:pb-0">
                        <span className="min-w-0 wrap-anywhere">
                          <span className="font-mono">{a.number}</span> {a.label}
                        </span>
                        <span className={cn("ml-auto min-w-0 wrap-anywhere text-right font-medium tabular-nums", BigInt(a.balance) < 0n && "text-destructive")}>
                          {money(a.balance)}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </CardContent>
            </Card>
          </div>
        ) : null}

        <div className="grid min-w-0 gap-4 xl:grid-cols-2">
          {cockpitHas(cockpit, "recent") && recent ? (
            <Card data-cockpit-block="recent">
              <CardHeader className="flex flex-row items-center justify-between gap-2">
                <CardTitle className="text-base">{d.recentTitle}</CardTitle>
                <Link href={`${base}/ecritures`} className="text-sm underline underline-offset-4">
                  {d.allEntries}
                </Link>
              </CardHeader>
              <CardContent>
                {recent.items.length === 0 ? (
                  <p className="text-muted-foreground text-sm">{d.recentEmpty}</p>
                ) : (
                  <ul className="flex flex-col gap-2 text-sm">
                    {recent.items.map((e) => (
                      <li key={e.id} className="grid grid-cols-[minmax(0,1fr)_auto] items-baseline gap-x-4 gap-y-1 border-b pb-2 last:border-b-0 last:pb-0">
                        {/* Lot 13A : libellé tronqué sur une ligne, montant toujours aligné à droite sur la même ligne. */}
                        <Link href={`${base}/ecritures/${e.id}`} className="min-w-0 underline-offset-4 hover:underline">
                          <span className="text-muted-foreground block text-xs tabular-nums">
                            {formatDate(e.entry_date, locale)} · {e.journal_code}{e.number ? ` n° ${e.number}` : ""}
                          </span>
                          <span className="block truncate" title={e.label}>{e.label}</span>
                        </Link>
                        <span className="flex min-w-0 items-center justify-end gap-2 self-center">
                          {e.status === "DRAFT" ? <Badge variant="outline">{d.draft}</Badge> : null}
                          <span className="whitespace-nowrap text-right font-medium tabular-nums">{money(e.total_debit)}</span>
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </CardContent>
            </Card>
          ) : null}

          {cockpitHas(cockpit, "setup") && setupPending ? (
            <Card data-cockpit-block="setup">
              <CardHeader>
                <CardTitle className="text-base">{d.setupTitle}</CardTitle>
              </CardHeader>
              <CardContent>
                <ul className="flex flex-col gap-3">
                  {steps.map((step) => (
                    <li key={step.href} className="flex items-start justify-between gap-3 border-b pb-3 last:border-b-0 last:pb-0">
                      <Link href={step.href} className="flex min-w-0 items-start gap-2 text-sm underline-offset-4 hover:underline">
                        {step.done ? <CircleCheck aria-hidden className="text-success mt-0.5 size-4 shrink-0" /> : <CircleDashed aria-hidden className="text-muted-foreground mt-0.5 size-4 shrink-0" />}
                        {step.label}
                      </Link>
                      <Badge variant={step.done ? "secondary" : "outline"}>{step.done ? d.done : d.todo}</Badge>
                    </li>
                  ))}
                </ul>
              </CardContent>
            </Card>
          ) : null}
        </div>

        {cockpitHas(cockpit, "footnote") && dashboard ? (
          <p className="text-muted-foreground text-xs">
            {d.postedOnly} {d.expertNotice}
          </p>
        ) : null}
      </div>
    </>
  );
}
