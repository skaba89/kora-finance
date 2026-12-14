"use client";

import { useId, useState } from "react";

import { BalanceChart } from "@/components/cashflow/balance-chart";
import { GroupedBars, Legend, SERIES } from "@/components/charts/chart-kit";
import { formatMoney } from "@/lib/format";
import type { Locale } from "@/lib/i18n/config";
import { aggregateWeekly, type Forecast } from "@/lib/cashflow";

type Labels = {
  balance: string;
  inflow: string;
  outflow: string;
  week: string;
  table: string;
  balanceTitle: string;
  flowsTitle: string;
  lowest: string;
  status: string;
  flat: string;
  noFlows: string;
};

/**
 * Prévision de trésorerie en deux graphiques synchronisés, chacun sur sa propre échelle
 * graduée (jamais deux axes dans un même graphique) : le solde projeté jour par jour,
 * puis les entrées et sorties agrégées par semaine. Survoler un jour met en avant sa
 * semaine ; la semaine retenue détaille ses montants exacts sous les graphiques.
 * Montants en BigInt de bout en bout.
 */
export function ForecastChart({
  forecast,
  currency,
  locale,
  labels,
}: {
  forecast: Forecast;
  currency: string;
  locale: Locale;
  labels: Labels;
}) {
  const [selected, setSelected] = useState(0);
  const [hoverWeek, setHoverWeek] = useState<number | null>(null);
  const weekSelectId = useId();
  const tag = locale === "en" ? "en-GB" : "fr-FR";
  const weeks = aggregateWeekly(forecast.days);
  const current = weeks[Math.max(0, Math.min(selected, weeks.length - 1))];
  if (!current) return null;

  // Semaine de chaque jour (les jours et les semaines sont dans l'ordre chronologique).
  const weekOfDay: number[] = [];
  let w = 0;
  for (const day of forecast.days) {
    while (w + 1 < weeks.length && (weeks[w + 1]?.week_start ?? "") <= day.flow_date) w += 1;
    weekOfDay.push(w);
  }

  const weekLabel = (iso: string) =>
    new Date(`${iso}T00:00:00Z`).toLocaleDateString(tag, { day: "numeric", month: "short", timeZone: "UTC" });
  const weekTitle = (iso: string) => `${labels.week} ${locale === "en" ? "of" : "du"} ${weekLabel(iso)}`;
  const highlight = (index: number | null) => {
    setHoverWeek(index);
    if (index !== null) setSelected(index);
  };

  return (
    <figure className="min-w-0 space-y-6">
      <section className="space-y-2">
        <h3 className="text-sm font-medium">{labels.balanceTitle}</h3>
        <BalanceChart
          days={forecast.days}
          currency={currency}
          locale={locale}
          labels={{ title: labels.balanceTitle, balance: labels.balance, inflow: labels.inflow, outflow: labels.outflow, lowest: labels.lowest, status: labels.status, flat: labels.flat }}
          onActiveChange={(day) => highlight(day === null ? null : (weekOfDay[day] ?? null))}
        />
      </section>
      <section className="space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-medium">{labels.flowsTitle}</h3>
          <Legend items={[{ label: labels.inflow, swatch: SERIES[0].bg }, { label: labels.outflow, swatch: SERIES[1].bg }]} />
        </div>
        <GroupedBars
          ariaLabel={labels.flowsTitle}
          emptyLabel={labels.noFlows}
          currency={currency}
          locale={locale}
          seriesLabels={[labels.inflow, labels.outflow]}
          active={hoverWeek}
          onActiveChange={highlight}
          groups={weeks.map((week) => ({
            key: week.week_start,
            tick: weekLabel(week.week_start),
            title: weekTitle(week.week_start),
            values: [week.inflow, week.outflow],
            footer: [{ label: labels.balance, value: formatMoney(week.end_balance, currency, locale) }],
          }))}
        />
      </section>
      <figcaption className="sr-only">{labels.table}</figcaption>
      <div className="bg-muted/40 space-y-3 rounded-lg p-3">
        <label htmlFor={weekSelectId} className="block text-sm font-medium">{labels.week}</label>
        <select
          id={weekSelectId}
          value={current.week_start}
          onChange={(event) => setSelected(weeks.findIndex((week) => week.week_start === event.target.value))}
          className="bg-background h-10 w-full rounded-md border px-3 text-sm sm:w-auto"
        >
          {weeks.map((week) => <option key={week.week_start} value={week.week_start}>{weekLabel(week.week_start)}</option>)}
        </select>
        <dl className="grid gap-3 sm:grid-cols-3" aria-live="polite">
          {([[labels.inflow, current.inflow], [labels.outflow, current.outflow], [labels.balance, current.end_balance]] as const).map(([label, amount]) => (
            <div key={label} className="min-w-0">
              <dt className="text-muted-foreground text-xs">{label}</dt>
              <dd className="wrap-anywhere font-semibold tabular-nums">{formatMoney(amount, currency, locale)}</dd>
            </div>
          ))}
        </dl>
      </div>
    </figure>
  );
}
