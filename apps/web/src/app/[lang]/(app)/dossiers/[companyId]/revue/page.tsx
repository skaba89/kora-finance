import type { Metadata } from "next";
import Link from "next/link";

import { ReadingAutoRefresh } from "@/components/attachments/reading-auto-refresh";
import { ActionForm } from "@/components/forms/action-form";
import { PeriodFilter } from "@/components/ledger/period-filter";
import { PageHeader } from "@/components/page-header";
import { IntegrityHistory } from "@/components/review/integrity-history";
import { IntegritySection } from "@/components/review/integrity-section";
import { Badge } from "@/components/ui/badge";
import { requestReviewCommentaryAction } from "@/lib/actions/ai-review";
import { runIntegrityCheckAction } from "@/lib/actions/integrity";
import type { components } from "@/lib/api/schema";
import {
  can,
  getAiEngine,
  getCompany,
  getCompanyIntegrity,
  getCompanyReview,
  getFiscalYears,
  getIntegrityRuns,
  getModuleCapabilities,
  getReviewCommentary,
} from "@/lib/dal";
import { formatDate, formatDateTime, formatMoney } from "@/lib/format";
import { interpolate } from "@/lib/i18n/interpolate";
import { getDictionary } from "@/lib/i18n/server";
import { dateWithin, pickFiscalYear } from "@/lib/periods";
import { cn } from "@/lib/utils";

type Finding = components["schemas"]["ReviewFindingOut"];
type Commentary = components["schemas"]["ReviewCommentaryOut"];

/** Vrai si les constats commentés ne sont plus ceux de la revue affichée. */
function reviewChanged(commentary: Commentary, findings: Finding[]): boolean {
  const key = (items: { rule: string; count: number }[]) =>
    items
      .map((f) => `${f.rule}:${f.count}`)
      .sort()
      .join("|");
  return key(commentary.findings) !== key(findings);
}

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getDictionary();
  return { title: t.review.title };
}

function one(value: string | string[] | undefined): string | undefined {
  return Array.isArray(value) ? value[0] : value;
}

const TONES: Record<Finding["severity"], string> = {
  important: "bg-destructive/10 text-destructive",
  attention: "bg-warning/10 text-warning",
  info: "bg-info/10 text-info",
};

/** Nombre d'éléments affichés, comparable à `count` (groupes pour les doublons). */
function shownCount(finding: Finding): number {
  if (finding.rule === "duplicate_entries") return new Set(finding.entries.map((e) => e.group)).size;
  return finding.entries.length + finding.accounts.length;
}

export default async function ReviewPage({ params, searchParams }: PageProps<"/[lang]/dossiers/[companyId]/revue">) {
  const { companyId } = await params;
  const query = await searchParams;
  const [{ t, locale }, company, years, capabilities] = await Promise.all([
    getDictionary(),
    getCompany(companyId),
    getFiscalYears(companyId),
    getModuleCapabilities(companyId),
  ]);
  const r = t.review;
  const a = t.aiReview;
  const aiEnabled = capabilities.some((row) => row.module === "ai" && row.configured_status === "enabled");
  const year = pickFiscalYear(years, one(query.exercice), new Date().toISOString().slice(0, 10));
  if (!year) {
    return (
      <>
        <PageHeader title={r.title} />
        <p className="text-muted-foreground text-sm">{t.reports.noFiscalYear}</p>
      </>
    );
  }
  const dateFrom = dateWithin(one(query.du), year) ?? year.start_date;
  const dateTo = dateWithin(one(query.au), year) ?? year.end_date;
  const periodQuery = { fiscal_year_id: year.id, date_from: dateFrom, date_to: dateTo };
  const [result, integrity, integrityRuns] = await Promise.all([
    getCompanyReview(companyId, periodQuery),
    getCompanyIntegrity(companyId, year.id),
    getIntegrityRuns(companyId, year.id),
  ]);
  const [commentary, engine] = aiEnabled && result.findings.length > 0
    ? await Promise.all([getReviewCommentary(companyId, periodQuery), getAiEngine()])
    : [null, "disabled" as const];
  const commentaryBlock = () => {
    if (!aiEnabled || result.findings.length === 0) return null;
    const busy = commentary?.status === "pending";
    return (
      <section aria-labelledby="commentaire-ia-titre" className="mb-6 flex flex-col gap-3 rounded-xl border bg-card p-4 sm:p-6">
        <h2 id="commentaire-ia-titre" className="font-medium">
          {a.title}
        </h2>
        <p className="text-muted-foreground text-sm">
          {interpolate(a.notice, { engine: t.aiEngine[engine] })} {a.expert}
        </p>
        {busy ? (
          <>
            <ReadingAutoRefresh />
            <p role="status" className="text-sm">
              {a.pending}
            </p>
          </>
        ) : null}
        {commentary?.status === "expired" ? <p role="status" className="text-sm">{a.expired}</p> : null}
        {commentary?.status === "failed" ? (
          <p role="status" className="text-sm">
            {a.errors[commentary.error_code ?? ""] ?? interpolate(a.failed, { code: commentary.error_code ?? "" })}
          </p>
        ) : null}
        {commentary?.commentary ? (
          <div className="flex flex-col gap-3">
            {reviewChanged(commentary, result.findings) ? <p className="text-warning text-sm">{a.changed}</p> : null}
            <p>{commentary.commentary.summary}</p>
            <ol className="flex flex-col gap-3">
              {commentary.commentary.items.map((item) => {
                const finding = commentary.findings.find((f) => f.rule === item.rule);
                return (
                  <li key={item.rule} className="rounded-lg border p-3 text-sm">
                    <p className="font-medium">
                      <a href={`#${item.rule}`} className="underline-offset-4 hover:underline">
                        {r.rules[item.rule].title}
                      </a>
                      {finding ? <span className="text-muted-foreground font-normal"> · {finding.count}</span> : null}
                    </p>
                    <p className="mt-1">{item.comment}</p>
                    {item.action ? (
                      <p className="text-muted-foreground mt-1">
                        <span className="font-medium">{a.action} :</span> {item.action}
                      </p>
                    ) : null}
                  </li>
                );
              })}
            </ol>
            {commentary.completed_at ? (
              <p className="text-muted-foreground text-xs">
                {interpolate(a.written, { date: formatDateTime(commentary.completed_at, locale) })}
              </p>
            ) : null}
          </div>
        ) : null}
        {busy ? null : (
          <ActionForm
            action={requestReviewCommentaryAction.bind(null, companyId)}
            submitLabel={commentary ? a.again : a.request}
            pendingLabel={t.common.pending}
            variant="outline"
          >
            <input type="hidden" name="fiscal_year_id" value={year.id} />
            <input type="hidden" name="date_from" value={dateFrom} />
            <input type="hidden" name="date_to" value={dateTo} />
          </ActionForm>
        )}
      </section>
    );
  };
  const currency = company.company.currency;
  const period = `exercice=${year.id}&du=${dateFrom}&au=${dateTo}`;
  const settings = { days: result.settings.draft_age_days, factor: result.settings.outlier_factor, min: result.settings.outlier_min_entries };
  const signed = (value: string) => {
    const amount = BigInt(value);
    const abs = amount < 0n ? -amount : amount;
    return `${formatMoney(abs, currency, locale)} ${amount < 0n ? t.reports.creditSide : t.reports.debitSide}`;
  };

  return (
    <>
      <PageHeader title={r.title} subtitle={r.subtitle} />
      <PeriodFilter
        key={JSON.stringify([year.id, dateFrom, dateTo])}
        years={years}
        yearId={year.id}
        dateFrom={dateFrom}
        dateTo={dateTo}
        locale={locale}
        labels={{ fiscalYear: t.reports.fiscalYear, from: t.reports.from, to: t.reports.to, show: t.reports.show }}
      />
      <p className="mb-4 rounded-lg border bg-info/5 p-3 text-info text-sm">{r.disclaimer}</p>
      {commentaryBlock()}

      {result.findings.length === 0 ? (
        <p className="rounded-xl border border-dashed p-6 text-center text-muted-foreground text-sm" role="status">
          {r.none}
        </p>
      ) : (
        <>
          <ul aria-label={r.summaryLabel} className="mb-6 flex flex-wrap gap-2">
            {result.findings.map((finding) => (
              <li key={finding.rule}>
                <a href={`#${finding.rule}`} className="inline-flex min-h-11 items-center gap-2 rounded-md border px-3 text-sm hover:bg-muted">
                  <Badge variant="outline" className={cn("border-transparent", TONES[finding.severity])}>
                    {r.severity[finding.severity]}
                  </Badge>
                  {r.rules[finding.rule].title} · {finding.count}
                </a>
              </li>
            ))}
          </ul>
          <div className="flex flex-col gap-6">
            {result.findings.map((finding) => {
              const rule = r.rules[finding.rule];
              const shown = shownCount(finding);
              return (
                <section
                  key={finding.rule}
                  id={finding.rule}
                  aria-labelledby={`${finding.rule}-titre`}
                  className="flex min-w-0 flex-col gap-3 rounded-xl border bg-card p-4 sm:p-6"
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant="outline" className={cn("border-transparent", TONES[finding.severity])}>
                      {r.severity[finding.severity]}
                    </Badge>
                    <h2 id={`${finding.rule}-titre`} className="font-medium">
                      {rule.title}
                    </h2>
                    <span className="text-muted-foreground text-sm">
                      {interpolate(finding.rule === "duplicate_entries" ? r.groups : r.count, { n: finding.count })}
                    </span>
                  </div>
                  <p className="text-muted-foreground text-sm">{interpolate(rule.body, settings)}</p>
                  {finding.entries.length > 0 ? (
                    <ul className="divide-y rounded-lg border text-sm">
                      {finding.entries.map((entry) => (
                        <li key={entry.id} className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 p-3">
                          <div className="min-w-0">
                            <Link href={`/dossiers/${companyId}/ecritures/${entry.id}`} className="break-words font-medium underline-offset-4 hover:underline">
                              {entry.label}
                            </Link>
                            <p className="text-muted-foreground">
                              {formatDate(entry.entry_date, locale)} · {entry.journal_code}{" "}
                              {entry.number === null ? r.draft : interpolate(r.number, { n: entry.number })}
                              {entry.reference ? ` · ${entry.reference}` : ""}
                              {entry.group === null ? "" : ` · ${interpolate(r.group, { n: entry.group })}`}
                            </p>
                          </div>
                          <span className="font-semibold tabular-nums">{formatMoney(BigInt(entry.amount), currency, locale)}</span>
                        </li>
                      ))}
                    </ul>
                  ) : null}
                  {finding.accounts.length > 0 ? (
                    <ul className="divide-y rounded-lg border text-sm">
                      {finding.accounts.map((account) => (
                        <li key={account.id} className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 p-3">
                          <Link href={`/dossiers/${companyId}/grand-livre?compte=${account.number}&${period}`} className="min-w-0 break-words underline-offset-4 hover:underline">
                            <span className="font-mono">{account.number}</span> {account.label}
                          </Link>
                          <span className="tabular-nums">
                            <span className="sr-only">{interpolate(r.balanceAt, { date: formatDate(result.date_to, locale) })} : </span>
                            <span className="font-semibold">{signed(account.balance)}</span>
                          </span>
                        </li>
                      ))}
                    </ul>
                  ) : null}
                  {shown < finding.count ? <p className="text-muted-foreground text-xs">{interpolate(r.shown, { shown })}</p> : null}
                </section>
              );
            })}
          </div>
        </>
      )}
      <IntegritySection result={integrity} companyId={companyId} labels={t.integrity} />
      <section aria-labelledby="integrite-historique-titre" className="mt-4 flex min-w-0 flex-col gap-3 rounded-xl border bg-card p-4 sm:p-6">
        <h2 id="integrite-historique-titre" className="font-medium">
          {t.integrity.history.title}
        </h2>
        {can(company, "entries:post") ? (
          <ActionForm
            action={runIntegrityCheckAction.bind(null, companyId)}
            submitLabel={t.integrity.history.run}
            pendingLabel={t.common.pending}
            variant="outline"
          >
            <input type="hidden" name="fiscal_year_id" value={year.id} />
          </ActionForm>
        ) : null}
        <IntegrityHistory runs={integrityRuns} labels={t.integrity} locale={locale} />
      </section>
      <p className="text-muted-foreground mt-4 text-xs">{interpolate(r.generatedAt, { date: formatDateTime(result.generated_at, locale) })}</p>
    </>
  );
}
