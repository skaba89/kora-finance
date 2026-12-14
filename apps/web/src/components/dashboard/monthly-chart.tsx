"use client";

import { GroupedBars, Legend, SERIES } from "@/components/charts/chart-kit";
import { formatMoney } from "@/lib/format";
import type { Locale } from "@/lib/i18n/config";

export type MonthPoint = { month: string; revenue: string; expenses: string };

type Labels = { revenue: string; expenses: string; gap: string; empty: string; month: string; table: string; title: string };

/**
 * Chiffre d'affaires et charges par mois : colonnes groupées sur une seule échelle
 * graduée, pleine largeur, infobulle au survol ou au clavier (avec l'écart CA − charges),
 * légende et tableau des chiffres exacts. Montants en BigInt, jamais en flottant.
 */
export function MonthlyChart({
  points,
  currency,
  locale,
  labels,
}: {
  points: MonthPoint[];
  currency: string;
  locale: Locale;
  labels: Labels;
}) {
  const tag = locale === "en" ? "en-GB" : "fr-FR";
  const monthName = (iso: string, style: "short" | "long") =>
    new Date(`${iso}T00:00:00Z`).toLocaleDateString(tag, { month: style, year: style === "long" ? "numeric" : undefined, timeZone: "UTC" });
  const money = (v: bigint) => formatMoney(v, currency, locale);

  return (
    <figure className="flex min-w-0 flex-col gap-3">
      <figcaption className="sr-only">{labels.title}</figcaption>
      <Legend items={[{ label: labels.revenue, swatch: SERIES[0].bg }, { label: labels.expenses, swatch: SERIES[1].bg }]} />
      <GroupedBars
        ariaLabel={labels.title}
        emptyLabel={labels.empty}
        currency={currency}
        locale={locale}
        seriesLabels={[labels.revenue, labels.expenses]}
        groups={points.map((p) => {
          const revenue = BigInt(p.revenue);
          const expenses = BigInt(p.expenses);
          return {
            key: p.month,
            tick: monthName(p.month, "short"),
            title: monthName(p.month, "long"),
            values: [revenue, expenses],
            footer: [{ label: labels.gap, value: money(revenue - expenses) }],
          };
        })}
      />
      <details className="text-sm">
        <summary className="text-muted-foreground hover:text-foreground cursor-pointer py-2 font-medium">{labels.table}</summary>
        <div className="min-w-0 overflow-x-auto">
          <table className="mt-2 w-full min-w-[28rem] text-left">
            <thead>
              <tr className="text-muted-foreground">
                <th className="py-1 font-normal">{labels.month}</th>
                <th className="py-1 text-right font-normal">{labels.revenue}</th>
                <th className="py-1 text-right font-normal">{labels.expenses}</th>
                <th className="py-1 text-right font-normal">{labels.gap}</th>
              </tr>
            </thead>
            <tbody>
              {points.map((p) => (
                <tr key={p.month} className="border-t">
                  <td className="py-1">{monthName(p.month, "long")}</td>
                  <td className="py-1 text-right tabular-nums">{money(BigInt(p.revenue))}</td>
                  <td className="py-1 text-right tabular-nums">{money(BigInt(p.expenses))}</td>
                  <td className="py-1 text-right tabular-nums">{money(BigInt(p.revenue) - BigInt(p.expenses))}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </figure>
  );
}
