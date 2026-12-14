"use client";

import { useId, useRef, useState, type PointerEvent } from "react";

import { AXIS_BOTTOM, AXIS_LEFT, CHART_TOP, ChartTooltip, EmptyOverlay, SERIES, ValueGrid, chartKeys, useElementWidth } from "@/components/charts/chart-kit";
import { compactAmount, valueAxis, yPosition } from "@/lib/chart-scale";
import { statusLabel, type DailyProjection } from "@/lib/cashflow";
import { formatMoney } from "@/lib/format";
import type { Locale } from "@/lib/i18n/config";

const PLOT_HEIGHT = 200;
const RIGHT = 12;

type Labels = { title: string; balance: string; inflow: string; outflow: string; lowest: string; status: string; flat: string };

/**
 * Solde projeté jour par jour : courbe et aire sur une seule échelle graduée, ligne zéro
 * appuyée, partie sous zéro teintée, point bas étiqueté. Réticule qui suit le pointeur
 * (aimanté au jour le plus proche) ou le clavier, infobulle aux montants exacts.
 */
export function BalanceChart({
  days,
  currency,
  locale,
  labels,
  onActiveChange,
}: {
  days: DailyProjection[];
  currency: string;
  locale: Locale;
  labels: Labels;
  onActiveChange?: (index: number | null) => void;
}) {
  const box = useRef<HTMLDivElement>(null);
  const width = Math.max(useElementWidth(box), 320);
  const clip = useId().replace(/:/g, "");
  const [active, setOwn] = useState<number | null>(null);
  const setActive = (index: number | null) => {
    setOwn(index);
    onActiveChange?.(index);
  };

  const balances = days.map((d) => BigInt(d.balance));
  const axis = valueAxis(balances, 4);
  const plotWidth = width - AXIS_LEFT - RIGHT;
  const step = days.length > 1 ? plotWidth / (days.length - 1) : 0;
  const xOf = (i: number) => AXIS_LEFT + (days.length > 1 ? i * step : plotWidth / 2);
  const yOf = (v: bigint) => CHART_TOP + yPosition(v, axis, PLOT_HEIGHT);
  const zero = yOf(0n);
  const height = CHART_TOP + PLOT_HEIGHT + AXIS_BOTTOM;

  const line = balances.map((b, i) => `${i === 0 ? "M" : "L"}${xOf(i).toFixed(2)},${yOf(b).toFixed(2)}`).join(" ");
  const area = `${line} L${xOf(balances.length - 1).toFixed(2)},${zero} L${xOf(0).toFixed(2)},${zero} Z`;
  const flat = balances.every((b) => b === balances[0]);
  const lowest = balances.reduce((lo, b, i) => (b < (balances[lo] ?? b) ? i : lo), 0);
  const lowY = yOf(balances[lowest] ?? 0n);
  const lowLabelY = lowY > CHART_TOP + PLOT_HEIGHT - 24 ? lowY - 10 : lowY + 18;
  const lowLabelX = Math.min(Math.max(xOf(lowest), AXIS_LEFT + 48), width - RIGHT - 48);

  const tag = locale === "en" ? "en-GB" : "fr-FR";
  const dateLabel = (iso: string, long = false) =>
    new Date(`${iso}T00:00:00Z`).toLocaleDateString(tag, long
      ? { weekday: "short", day: "numeric", month: "long", year: "numeric", timeZone: "UTC" }
      : { day: "numeric", month: "short", timeZone: "UTC" });
  const tickEvery = Math.max(1, Math.ceil(days.length / Math.max(2, Math.floor(plotWidth / 80))));
  const money = (v: bigint) => formatMoney(v, currency, locale);
  const shown = active === null ? undefined : days[active];

  const track = (event: PointerEvent<SVGRectElement>) => {
    const rect = event.currentTarget.getBoundingClientRect();
    const offset = event.clientX - rect.left;
    const index = step > 0 ? Math.round(offset / ((rect.width / plotWidth) * step)) : 0;
    setActive(Math.min(days.length - 1, Math.max(0, index)));
  };

  return (
    <div ref={box} className="relative min-w-0">
      <svg
        width={width}
        height={height}
        viewBox={`0 0 ${width} ${height}`}
        role="group"
        aria-label={labels.title}
        tabIndex={0}
        onKeyDown={(event) => chartKeys(event, active, days.length, setActive)}
        onBlur={() => setActive(null)}
        className="focus-visible:ring-ring/50 block max-w-full rounded-md outline-none focus-visible:ring-[3px]"
      >
        <defs>
          <clipPath id={`${clip}-neg`}>
            <rect x={0} y={zero} width={width} height={Math.max(0, height - zero)} />
          </clipPath>
        </defs>
        <ValueGrid ticks={axis.ticks} axis={axis} plotHeight={PLOT_HEIGHT} width={width - RIGHT} currency={currency} locale={locale} />
        <path d={area} className={`${SERIES[0].fill} opacity-10`} />
        <path d={area} clipPath={`url(#${clip}-neg)`} className="fill-destructive opacity-20" />
        <path d={line} fill="none" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" className={SERIES[0].stroke} />
        {days.map((day, i) =>
          i % tickEvery === 0 ? (
            <text key={day.flow_date} x={xOf(i)} y={CHART_TOP + PLOT_HEIGHT + 17} textAnchor={i === 0 ? "start" : "middle"} className="fill-muted-foreground text-[11px]" aria-hidden>
              {dateLabel(day.flow_date)}
            </text>
          ) : null,
        )}
        {flat ? <EmptyOverlay x={AXIS_LEFT} width={plotWidth} label={labels.flat} /> : null}
        {days.length > 1 && !flat ? (
          <g aria-hidden>
            <circle cx={xOf(lowest)} cy={lowY} r={4} strokeWidth={2} className={`${SERIES[0].fill} stroke-background`} />
            <text x={lowLabelX} y={lowLabelY} textAnchor="middle" className="fill-foreground text-[11px] font-medium">
              {labels.lowest} · {compactAmount(balances[lowest] ?? 0n, currency, locale)}
            </text>
          </g>
        ) : null}
        {shown && active !== null ? (
          <g aria-hidden className="pointer-events-none">
            <line x1={xOf(active)} x2={xOf(active)} y1={CHART_TOP} y2={CHART_TOP + PLOT_HEIGHT} className="stroke-foreground/40" strokeWidth={1} />
            <circle cx={xOf(active)} cy={yOf(balances[active] ?? 0n)} r={5} strokeWidth={2} className={`${SERIES[0].fill} stroke-background`} />
          </g>
        ) : null}
        <rect
          x={AXIS_LEFT}
          y={CHART_TOP}
          width={plotWidth}
          height={PLOT_HEIGHT}
          className="fill-transparent"
          style={{ touchAction: "pan-y" }}
          onPointerMove={track}
          onPointerDown={track}
          onPointerLeave={() => setActive(null)}
        />
      </svg>
      {shown && active !== null ? (
        <ChartTooltip
          x={xOf(active)}
          width={width}
          title={dateLabel(shown.flow_date, true)}
          rows={[
            { label: labels.balance, value: money(BigInt(shown.balance)), swatch: SERIES[0].bg },
            { label: labels.inflow, value: money(BigInt(shown.inflow)), strong: false },
            { label: labels.outflow, value: money(BigInt(shown.outflow)), strong: false },
          ]}
          footer={[{ label: labels.status, value: statusLabel(shown.status, locale), strong: false }]}
        />
      ) : null}
      <p className="sr-only" aria-live="polite">
        {shown
          ? `${dateLabel(shown.flow_date, true)} : ${labels.balance} ${money(BigInt(shown.balance))}, ${labels.inflow} ${money(BigInt(shown.inflow))}, ${labels.outflow} ${money(BigInt(shown.outflow))}, ${labels.status} ${statusLabel(shown.status, locale)}`
          : ""}
      </p>
    </div>
  );
}
