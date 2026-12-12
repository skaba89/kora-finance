import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { DataTable } from "@/components/data-table";
import { PageHeader } from "@/components/page-header";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api, read } from "@/lib/api/server";
import type { components } from "@/lib/api/schema";
import { can, getCompany } from "@/lib/dal";
import { formatDate } from "@/lib/format";
import { getDictionary } from "@/lib/i18n/server";

type CalendarOut = components["schemas"]["FiscalCalendarOut"];
type PreparationsOut = components["schemas"]["FiscalPreparationsOut"];
type ReviewsOut = components["schemas"]["FiscalRuleReviewsOut"];

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getDictionary();
  return { title: t.fiscalCalendar.title };
}

function pickString(value: string | string[] | undefined): string | undefined {
  return typeof value === "string" && value.trim() !== "" ? value : undefined;
}

function parseYearMonth(query: Record<string, string | string[] | undefined>): {
  year: number;
  month: number;
  on: string;
} {
  const now = new Date();
  const yearRaw = Number(pickString(query.year) ?? now.getUTCFullYear());
  const monthRaw = Number(pickString(query.month) ?? now.getUTCMonth() + 1);
  const year = Number.isInteger(yearRaw) && yearRaw >= 2026 && yearRaw <= 2100 ? yearRaw : 2026;
  const month = Number.isInteger(monthRaw) && monthRaw >= 1 && monthRaw <= 12 ? monthRaw : 1;
  const on = `${year}-${String(month).padStart(2, "0")}-01`;
  return { year, month, on };
}

export default async function FiscalCalendarPage({
  params,
  searchParams,
}: PageProps<"/[lang]/dossiers/[companyId]/calendrier-fiscal">) {
  const { companyId } = await params;
  const query = await searchParams;
  const [{ t, locale }, company] = await Promise.all([getDictionary(), getCompany(companyId)]);
  if (!can(company, "taxes:read")) notFound();

  const labels = t.fiscalCalendar;
  const { year, month, on } = parseYearMonth(query);
  const statusLabels = {
    sourced_official: labels.statusOfficial,
    sourced_secondary: labels.statusSecondary,
    unverified: labels.statusUnverified,
  } as const;
  const periodLabels = {
    month: labels.periodMonth,
    year: labels.periodYear,
    on_demand: labels.periodOnDemand,
  } as const;

  const client = await api();
  const [calendar, preparations, reviews]: [CalendarOut, PreparationsOut, ReviewsOut] =
    await Promise.all([
      read(
        client.GET("/api/v1/companies/{company_id}/fiscal/calendar", {
          params: { path: { company_id: companyId }, query: { year, month } },
        }),
      ),
      read(
        client.GET("/api/v1/companies/{company_id}/fiscal/preparations", {
          params: { path: { company_id: companyId }, query: { on } },
        }),
      ),
      read(
        client.GET("/api/v1/companies/{company_id}/fiscal/rule-reviews", {
          params: { path: { company_id: companyId }, query: { on } },
        }),
      ),
    ]);

  return (
    <>
      <PageHeader title={labels.title} subtitle={labels.subtitle} />
      <Alert className="mb-6" role="alert">
        <AlertTitle>{labels.disclaimerTitle}</AlertTitle>
        <AlertDescription>{labels.disclaimer}</AlertDescription>
      </Alert>

      <form method="get" className="mb-6 flex flex-wrap items-end gap-3">
        <label className="grid gap-1 text-sm">
          {labels.yearLabel}
          <input
            name="year"
            type="number"
            min={2026}
            max={2100}
            defaultValue={year}
            className="bg-background min-h-11 w-28 rounded-lg border px-3"
          />
        </label>
        <label className="grid gap-1 text-sm">
          {labels.monthLabel}
          <input
            name="month"
            type="number"
            min={1}
            max={12}
            defaultValue={month}
            className="bg-background min-h-11 w-24 rounded-lg border px-3"
          />
        </label>
        <button type="submit" className="bg-primary text-primary-foreground min-h-11 rounded-lg px-4">
          {labels.show}
        </button>
      </form>

      <Card className="mb-8">
        <CardHeader>
          <CardTitle className="text-base">{labels.calendarTitle}</CardTitle>
        </CardHeader>
        <CardContent>
          {calendar.obligations.length === 0 ? (
            <p role="status">{labels.emptyCalendar}</p>
          ) : (
            <DataTable label={labels.calendarTitle}>
              <TableHeader>
                <TableRow>
                  <TableHead>{labels.period}</TableHead>
                  <TableHead>{labels.dueDate}</TableHead>
                  <TableHead>{labels.legalBasis}</TableHead>
                  <TableHead className="hidden md:table-cell">{labels.notes}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {calendar.obligations.map((item) => (
                  <TableRow key={item.code} data-obligation={item.code}>
                    <TableCell className="whitespace-normal">
                      <p className="font-medium">{item.label}</p>
                      <p className="text-muted-foreground text-xs">
                        {formatDate(item.period_start, locale)} → {formatDate(item.period_end, locale)}
                      </p>
                    </TableCell>
                    <TableCell>
                      {item.due_date ? formatDate(item.due_date, locale) : labels.noDueDate}
                      <div className="mt-1">
                        <Badge variant={item.deadline_sourced ? "secondary" : "outline"}>
                          {item.deadline_sourced ? labels.sourced : labels.unsourced}
                        </Badge>
                      </div>
                    </TableCell>
                    <TableCell className="whitespace-normal text-sm">{item.legal_basis}</TableCell>
                    <TableCell className="text-muted-foreground hidden whitespace-normal text-sm md:table-cell">
                      {item.notes}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </DataTable>
          )}
        </CardContent>
      </Card>

      <Card className="mb-8">
        <CardHeader>
          <CardTitle className="text-base">{labels.preparationsTitle}</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          {preparations.packs.map((pack) => (
            <div key={pack.code} className="rounded-lg border p-4" data-pack={pack.code}>
              <div className="flex flex-wrap items-center gap-2">
                <p className="font-medium">{pack.label}</p>
                <Badge variant="outline">{periodLabels[pack.period_kind]}</Badge>
                <Badge variant={pack.emission_blocked ? "outline" : "secondary"}>
                  {pack.emission_blocked ? labels.emissionBlocked : labels.emissionReady}
                </Badge>
              </div>
              <p className="text-muted-foreground mt-2 text-sm">{pack.notes}</p>
              {pack.blockers.length > 0 ? (
                <p className="mt-2 text-sm">
                  {labels.blockers} : <span className="font-mono text-xs">{pack.blockers.join(", ")}</span>
                </p>
              ) : null}
            </div>
          ))}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">{labels.reviewsTitle}</CardTitle>
          <p className="text-muted-foreground text-sm">{labels.persistenceNote}</p>
        </CardHeader>
        <CardContent>
          <DataTable label={labels.reviewsTitle}>
            <TableHeader>
              <TableRow>
                <TableHead>Code</TableHead>
                <TableHead>{labels.reviewStatus}</TableHead>
                <TableHead>{labels.sourceNotApproval}</TableHead>
                <TableHead className="hidden md:table-cell">{labels.notes}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {reviews.reviews.map((item) => (
                <TableRow key={item.code} data-review={item.code}>
                  <TableCell className="whitespace-normal">
                    <p className="font-mono text-xs">{item.code}</p>
                    <p className="text-sm">{item.label}</p>
                  </TableCell>
                  <TableCell>
                    <Badge variant="outline">{statusLabels[item.status]}</Badge>
                    <div className="mt-1">
                      <Badge variant={item.reviewed_for_emission ? "secondary" : "outline"}>
                        {item.reviewed_for_emission ? labels.reviewed : labels.notReviewed}
                      </Badge>
                    </div>
                  </TableCell>
                  <TableCell>
                    {item.documentary_source_is_not_approval ? labels.sourceNotApproval : "—"}
                  </TableCell>
                  <TableCell className="text-muted-foreground hidden whitespace-normal text-sm md:table-cell">
                    {item.blocker_reason ?? "—"}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </DataTable>
        </CardContent>
      </Card>
    </>
  );
}
