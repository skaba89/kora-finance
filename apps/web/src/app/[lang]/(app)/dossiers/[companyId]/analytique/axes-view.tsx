import { Download } from "lucide-react";
import Link from "next/link";

import { AnalyticsTabs } from "@/components/analytics/analytics-tabs";
import { AxisAllocationForm } from "@/components/analytics/axis-allocation-form";
import { AxisHistory } from "@/components/analytics/axis-history";
import { AxisReport } from "@/components/analytics/axis-report";
import { AxisCatalogue, AxisSetup } from "@/components/analytics/axis-setup";
import { PeriodFilter } from "@/components/ledger/period-filter";
import { PageHeader } from "@/components/page-header";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { createAxisAction, createAxisTemplateAction, createAxisValueAction, saveAxisAllocationAction } from "@/lib/actions/analytics";
import { api, read } from "@/lib/api/server";
import { can, type getCompany, type getFiscalYears } from "@/lib/dal";
import { axisExportHref } from "@/lib/exports";
import { formatDate, formatMoney } from "@/lib/format";
import type { Locale } from "@/lib/i18n/config";
import { dateWithin } from "@/lib/periods";

const PAGE = 50;

type Years = Awaited<ReturnType<typeof getFiscalYears>>;
type Query = Record<string, string | string[] | undefined>;

const one = (value: string | string[] | undefined) => (typeof value === "string" ? value : undefined);

/** Vue « Par axe » (P07-C) : accès et module déjà contrôlés par la page. */
export async function AxesView({ company, years, year, query, locale, title }: {
  company: Awaited<ReturnType<typeof getCompany>>;
  years: Years;
  year: Years[number];
  query: Query;
  locale: Locale;
  title: string;
}) {
  const companyId = company.company.id;
  const currency = company.company.currency;
  const english = locale === "en";
  const tr = (fr: string, en: string) => (english ? en : fr);
  const writable = can(company, "entries:write");
  const base = `/dossiers/${companyId}/analytique`;
  const client = await api();
  const axes = (await read(client.GET("/api/v1/companies/{company_id}/analytics/axes", { params: { path: { company_id: companyId }, query: { limit: 200 } } }))).items;
  const axis = axes.find(item => item.id === one(query.axe)) ?? axes.find(item => item.is_active) ?? axes[0];
  const header = (
    <>
      <PageHeader title={title} subtitle={tr("Produits, charges et marge par axe, sans modification du grand livre", "Income, expenses and margin by axis, with no change to the general ledger")} />
      <AnalyticsTabs base={base} yearId={year.id} current="axes" english={english} />
    </>
  );
  const catalogue = <AxisCatalogue axes={axes} createAction={writable ? createAxisAction.bind(null, companyId, english) : undefined} english={english} />;
  if (!axis) return <>{header}{catalogue}</>;

  const path = { company_id: companyId, axis_id: axis.id };
  const pendingOnly = query.filtre === "a-ventiler";
  const offset = Math.max(0, Number.parseInt(one(query.debut) ?? "0", 10) || 0);
  const dateFrom = dateWithin(one(query.du), year) ?? year.start_date;
  const dateTo = dateWithin(one(query.au), year) ?? year.end_date;
  const [values, templates, lines] = await Promise.all([
    read(client.GET("/api/v1/companies/{company_id}/analytics/axes/{axis_id}/values", { params: { path, query: { limit: 200 } } })),
    read(client.GET("/api/v1/companies/{company_id}/analytics/axes/{axis_id}/templates", { params: { path, query: { limit: 200 } } })),
    read(client.GET("/api/v1/companies/{company_id}/analytics/lines", { params: { path: { company_id: companyId }, query: { fiscal_year_id: year.id, axis_id: axis.id, pending_only: pendingOnly, limit: PAGE, offset } } })),
  ]);
  const requested = new Set([query.valeur ?? []].flat());
  const selected = values.items.filter(value => requested.has(value.id)).map(value => value.id);
  const periodValid = dateFrom <= dateTo;
  const opened = lines.items.find(line => line.allocated && line.line_id === one(query.ligne));
  const [report, history] = await Promise.all([
    periodValid
      ? read(client.GET("/api/v1/companies/{company_id}/analytics/axes/{axis_id}/report", { params: { path, query: { fiscal_year_id: year.id, date_from: dateFrom, date_to: dateTo, ...(selected.length > 0 ? { value_id: selected } : {}) } } }))
      : null,
    opened
      ? read(client.GET("/api/v1/companies/{company_id}/analytics/axes/{axis_id}/lines/{line_id}/allocation", { params: { path: { ...path, line_id: opened.line_id } } }))
      : null,
  ]);
  const href = (changes: Record<string, string | undefined>, anchor = "") => {
    const search = new URLSearchParams({ exercice: year.id, vue: "axes", axe: axis.id, du: dateFrom, au: dateTo });
    for (const value of selected) search.append("valeur", value);
    for (const [key, value] of Object.entries({ filtre: pendingOnly ? "a-ventiler" : undefined, debut: offset > 0 ? String(offset) : undefined, ...changes })) {
      if (value !== undefined) search.set(key, value);
    }
    return `${base}?${search.toString()}${anchor}`;
  };
  // L'exercice clôturé est aussi refusé par l'API : ici, on évite de proposer une action impossible.
  const editable = writable && axis.is_active && year.status === "OPEN" && values.items.length > 0;
  const weights = Object.fromEntries((history?.versions[0]?.shares ?? []).map(share => [share.value_id, share.weight]));

  return (
    <>
      {header}
      <PeriodFilter years={years} yearId={year.id} dateFrom={dateFrom} dateTo={dateTo} locale={locale} labels={{ fiscalYear: tr("Exercice", "Fiscal year"), from: tr("Du", "From"), to: tr("Au", "To"), show: tr("Afficher", "Show") }}>
        <input type="hidden" name="vue" value="axes" />
        <label className="grid gap-1.5 text-sm">
          {tr("Axe", "Axis")}
          <select name="axe" defaultValue={axis.id} className="border-input bg-background min-h-11 max-w-full rounded-lg border px-3 text-sm">
            {axes.map(item => <option key={item.id} value={item.id}>{item.code} — {item.label}</option>)}
          </select>
        </label>
        {values.items.length > 0 && (
          <details className="w-full" open={selected.length > 0}>
            <summary className="text-primary cursor-pointer text-sm">{tr("Filtrer par valeur", "Filter by value")}</summary>
            <fieldset className="mt-2 flex flex-wrap gap-x-4 gap-y-1">
              <legend className="sr-only">{tr("Valeurs affichées dans le rapport", "Values shown in the report")}</legend>
              {values.items.map(value => (
                <label key={value.id} className="flex min-h-11 items-center gap-2 text-sm">
                  <input type="checkbox" name="valeur" value={value.id} defaultChecked={selected.includes(value.id)} className="size-4" />
                  {value.code}
                </label>
              ))}
            </fieldset>
          </details>
        )}
      </PeriodFilter>

      <section aria-labelledby="marge">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 id="marge" className="text-lg font-semibold">{tr(`Marge — axe ${axis.code}`, `Margin — ${axis.code} axis`)}</h2>
          {report && (
            <div className="flex flex-wrap gap-2" role="group" aria-label={tr("Exporter la marge par axe", "Export margin by axis")}>
              {(["pdf", "xlsx"] as const).map(format => (
                <Button key={format} asChild variant="outline" size="sm">
                  <a href={axisExportHref(companyId, format, { fiscalYearId: year.id, axisId: axis.id, dateFrom, dateTo, valueIds: selected })} download>
                    <Download aria-hidden className="size-4" />{format === "pdf" ? "PDF" : "Excel"}
                  </a>
                </Button>
              ))}
            </div>
          )}
        </div>
        <p className="text-muted-foreground mb-3 text-sm">{tr("Écritures validées : produits (classe 7) moins charges (classe 6). La classe 8 n'est pas comprise : ce n'est pas le résultat net.", "Posted entries: income (class 7) minus expenses (class 6). Class 8 is excluded: this is not the net result.")}</p>
        {report ? (
          <AxisReport report={report} currency={currency} english={english} />
        ) : (
          <Alert variant="destructive"><AlertDescription>{tr("La date de fin précède la date de début.", "The end date is before the start date.")}</AlertDescription></Alert>
        )}
      </section>

      {/* `key` : les formulaires d'un autre axe repartent de zéro. */}
      <AxisSetup
        key={axis.id}
        axis={axis}
        values={values.items}
        valuesTotal={values.total}
        templates={templates.items}
        actions={writable && axis.is_active ? { createValue: createAxisValueAction.bind(null, companyId, axis.id, english), createTemplate: createAxisTemplateAction.bind(null, companyId, axis.id, english) } : undefined}
        english={english}
      />
      {catalogue}

      <section className="mt-6" aria-labelledby="lignes-axe">
        <h2 id="lignes-axe" className="mb-3 text-lg font-semibold">{tr(`Lignes à ventiler sur l'axe ${axis.code}`, `Lines to allocate on axis ${axis.code}`)}</h2>
        {writable && year.status !== "OPEN" && <p role="status" className="text-muted-foreground mb-3 text-sm">{tr("Exercice clôturé : les ventilations ne sont plus modifiables.", "Closed fiscal year: allocations can no longer be changed.")}</p>}
        <nav className="mb-3 flex flex-wrap gap-2 text-sm" aria-label={tr("Filtrer les lignes", "Filter lines")}>
          <Link href={href({ filtre: undefined, debut: undefined })} aria-current={pendingOnly ? undefined : "page"} className="rounded-full border px-3 py-1 aria-[current=page]:bg-primary aria-[current=page]:text-primary-foreground">{tr("Toutes", "All")}</Link>
          <Link href={href({ filtre: "a-ventiler", debut: undefined })} aria-current={pendingOnly ? "page" : undefined} className="rounded-full border px-3 py-1 aria-[current=page]:bg-primary aria-[current=page]:text-primary-foreground">{tr("À ventiler", "To allocate")}</Link>
        </nav>
        {lines.items.length === 0 ? (
          <p role="status" className="text-muted-foreground">{tr("Aucune ligne validée de charges ou de produits pour ce filtre.", "No posted expense or income line for this filter.")}</p>
        ) : (
          <ul className="space-y-3">
            {lines.items.map(line => (
              <li key={line.line_id} id={`ligne-${line.line_id}`} data-axis-line={line.line_id} className="rounded-xl border p-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className="font-medium">{line.account_number} — {line.account_label}</p>
                    <p className="text-muted-foreground text-sm">{formatDate(line.entry_date, locale)} · {line.journal_code}{line.entry_number === null ? "" : ` n° ${line.entry_number}`} · {line.line_label ?? line.entry_label}</p>
                  </div>
                  <div className="text-right">
                    <p className="font-semibold tabular-nums">{formatMoney(BigInt(line.amount), currency, locale)}</p>
                    <p className={line.allocated ? "text-sm text-emerald-700 dark:text-emerald-400" : "text-sm text-amber-700 dark:text-amber-300"}>{line.allocated ? tr(`Ventilée · version ${line.version}`, `Allocated · version ${line.version}`) : tr("À ventiler", "To allocate")}</p>
                  </div>
                </div>
                {line.allocated && line.line_id !== opened?.line_id && (
                  <Link href={href({ ligne: line.line_id }, `#ligne-${line.line_id}`)} className="text-primary mt-3 inline-flex min-h-11 items-center text-sm underline-offset-4 hover:underline">{editable ? tr("Historique et correction", "History and correction") : tr("Historique", "History")}</Link>
                )}
                {history && line.line_id === opened?.line_id && (
                  <div className="mt-3 space-y-4">
                    <AxisHistory versions={history.versions} values={values.items} templates={templates.items} currency={currency} english={english} />
                    {editable && (
                      <AxisAllocationForm key={history.current_version} action={saveAxisAllocationAction.bind(null, { companyId, axisId: axis.id, lineId: line.line_id, expectedVersion: history.current_version }, english)} lineId={line.line_id} values={values.items} templates={templates.items} english={english} correction={{ weights }} />
                    )}
                  </div>
                )}
                {editable && !line.allocated && (
                  <details className="mt-3">
                    <summary className="text-primary cursor-pointer text-sm font-medium">{tr("Ventiler cette ligne", "Allocate this line")}</summary>
                    <div className="mt-3">
                      <AxisAllocationForm action={saveAxisAllocationAction.bind(null, { companyId, axisId: axis.id, lineId: line.line_id, expectedVersion: 0 }, english)} lineId={line.line_id} values={values.items} templates={templates.items} english={english} />
                    </div>
                  </details>
                )}
              </li>
            ))}
          </ul>
        )}
        <nav className="mt-3 flex gap-3 text-sm" aria-label={tr("Pagination des lignes", "Line pagination")}>
          {offset > 0 && <Link href={href({ debut: String(Math.max(0, offset - PAGE)) })} className="text-primary underline-offset-4 hover:underline">{tr("Précédent", "Previous")}</Link>}
          {offset + lines.items.length < lines.total && <Link href={href({ debut: String(offset + PAGE) })} className="text-primary underline-offset-4 hover:underline">{tr("Suivant", "Next")}</Link>}
        </nav>
      </section>
    </>
  );
}
