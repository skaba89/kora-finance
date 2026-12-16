import type { Metadata } from "next";
import Link from "next/link";

import { PeriodFilter } from "@/components/ledger/period-filter";
import { PageHeader } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import type { components } from "@/lib/api/schema";
import { getCompany, getCompanyReview, getFiscalYears } from "@/lib/dal";
import { formatDate, formatDateTime, formatMoney } from "@/lib/format";
import { interpolate } from "@/lib/i18n/interpolate";
import { getDictionary } from "@/lib/i18n/server";
import { dateWithin, pickFiscalYear } from "@/lib/periods";
import { cn } from "@/lib/utils";

type Finding = components["schemas"]["ReviewFindingOut"];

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
  const [{ t, locale }, company, years] = await Promise.all([getDictionary(), getCompany(companyId), getFiscalYears(companyId)]);
  const r = t.review;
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
  const result = await getCompanyReview(companyId, { fiscal_year_id: year.id, date_from: dateFrom, date_to: dateTo });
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
      <p className="text-muted-foreground mt-4 text-xs">{interpolate(r.generatedAt, { date: formatDateTime(result.generated_at, locale) })}</p>
    </>
  );
}
