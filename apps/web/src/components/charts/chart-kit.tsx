"use client";

import { useEffect, useRef, useState, type KeyboardEvent, type RefObject } from "react";

import { compactAmount, valueAxis, yPosition } from "@/lib/chart-scale";
import { formatMoney } from "@/lib/format";
import type { Locale } from "@/lib/i18n/config";

/**
 * Briques communes des graphiques financiers (tableau de bord, prévision de trésorerie).
 * Couleurs : les deux premières teintes de la palette catégorielle validée (bleu, orange),
 * dans cet ordre, jamais réaffectées ; le texte reste dans les encres du thème.
 */
export const SERIES = [
  { fill: "fill-[#2a78d6] dark:fill-[#3987e5]", stroke: "stroke-[#2a78d6] dark:stroke-[#3987e5]", bg: "bg-[#2a78d6] dark:bg-[#3987e5]" },
  { fill: "fill-[#eb6834] dark:fill-[#d95926]", stroke: "stroke-[#eb6834] dark:stroke-[#d95926]", bg: "bg-[#eb6834] dark:bg-[#d95926]" },
] as const;

export const AXIS_LEFT = 52;
export const CHART_TOP = 12;
export const AXIS_BOTTOM = 26;

/** Largeur réelle du conteneur (ResizeObserver) ; valeur de repli au premier rendu. */
export function useElementWidth(ref: RefObject<HTMLElement | null>, fallback = 640): number {
  const [width, setWidth] = useState(fallback);
  useEffect(() => {
    const node = ref.current;
    if (!node || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(([entry]) => {
      const next = Math.floor(entry?.contentRect.width ?? 0);
      if (next > 0) setWidth(next);
    });
    observer.observe(node);
    return () => observer.disconnect();
  }, [ref]);
  return width;
}

/** Navigation clavier commune : flèches, Début/Fin, Échap. */
export function chartKeys(
  event: KeyboardEvent,
  active: number | null,
  count: number,
  setActive: (index: number | null) => void,
) {
  const current = active ?? -1;
  const moves: Record<string, number> = {
    ArrowRight: Math.min(count - 1, current + 1),
    ArrowLeft: Math.max(0, current < 0 ? 0 : current - 1),
    Home: 0,
    End: count - 1,
  };
  if (event.key in moves) {
    event.preventDefault();
    setActive(moves[event.key] ?? 0);
  } else if (event.key === "Escape") {
    setActive(null);
  }
}

export type TooltipRow = { label: string; value: string; swatch?: string; strong?: boolean };

/**
 * Infobulle : la valeur prime, le libellé suit ; repère de série en trait court.
 * Placée à droite du point, ou à gauche dans la moitié droite du graphique.
 */
export function ChartTooltip({ x, width, title, rows, footer }: {
  x: number;
  width: number;
  title: string;
  rows: TooltipRow[];
  footer?: TooltipRow[];
}) {
  const left = x > width / 2;
  return (
    <div
      aria-hidden
      className="bg-popover text-popover-foreground pointer-events-none absolute top-2 z-10 min-w-44 rounded-lg border px-3 py-2 text-xs shadow-lg motion-safe:transition-[left] motion-safe:duration-100"
      style={{ left: x, transform: left ? "translateX(calc(-100% - 12px))" : "translateX(12px)" }}
    >
      <p className="text-muted-foreground mb-1.5 font-medium">{title}</p>
      <dl className="grid gap-1">
        {rows.map((row) => <Row key={row.label} row={row} />)}
      </dl>
      {footer && footer.length > 0 ? (
        <dl className="mt-1.5 grid gap-1 border-t pt-1.5">
          {footer.map((row) => <Row key={row.label} row={row} />)}
        </dl>
      ) : null}
    </div>
  );
}

function Row({ row }: { row: TooltipRow }) {
  return (
    <div className="flex items-center justify-between gap-4">
      <dt className="text-muted-foreground flex items-center gap-1.5">
        {row.swatch ? <span className={`inline-block h-0.5 w-3 rounded-full ${row.swatch}`} /> : null}
        {row.label}
      </dt>
      <dd className={`tabular-nums whitespace-nowrap ${row.strong === false ? "" : "font-semibold"}`}>{row.value}</dd>
    </div>
  );
}

/** Légende : carré arrondi (repère des colonnes) ou trait (repère des courbes). */
export function Legend({ items }: { items: { label: string; swatch: string; line?: boolean }[] }) {
  return (
    <ul className="text-muted-foreground flex flex-wrap items-center gap-x-4 gap-y-1 text-xs" aria-hidden>
      {items.map((item) => (
        <li key={item.label} className="flex items-center gap-1.5">
          <span className={item.line ? `inline-block h-0.5 w-3.5 rounded-full ${item.swatch}` : `inline-block size-2.5 rounded-[3px] ${item.swatch}`} />
          {item.label}
        </li>
      ))}
    </ul>
  );
}

/** Graduations horizontales discrètes et libellés abrégés de l'axe des montants. */
export function ValueGrid({ ticks, axis, plotHeight, width, currency, locale }: {
  ticks: bigint[];
  axis: ReturnType<typeof valueAxis>;
  plotHeight: number;
  width: number;
  currency: string;
  locale: Locale;
}) {
  return (
    <g aria-hidden>
      {ticks.map((tick) => {
        const y = CHART_TOP + yPosition(tick, axis, plotHeight);
        return (
          <g key={tick.toString()}>
            <line
              x1={AXIS_LEFT}
              x2={width}
              y1={y}
              y2={y}
              className={tick === 0n ? "stroke-foreground/40" : "stroke-border"}
              strokeDasharray={tick === 0n ? undefined : "2 4"}
            />
            <text x={AXIS_LEFT - 8} y={y} dy="0.32em" textAnchor="end" className="fill-muted-foreground text-[10px] tabular-nums">
              {compactAmount(tick, currency, locale)}
            </text>
          </g>
        );
      })}
    </g>
  );
}

/** Message centré sur la zone de tracé quand aucune valeur n'est différente de zéro. */
export function EmptyOverlay({ x, width, label }: { x: number; width: number; label: string }) {
  return (
    <text x={x + width / 2} y={CHART_TOP + 90} textAnchor="middle" className="fill-muted-foreground text-xs">
      {label}
    </text>
  );
}

/** Colonne posée sur la ligne de base, extrémité arrondie (4 px) du côté de la valeur. */
export function columnPath(x: number, baseline: number, w: number, top: number): string {
  const h = baseline - top;
  if (h === 0) return "";
  const up = h > 0;
  const r = Math.min(4, Math.abs(h), w / 2);
  const s = up ? 1 : -1;
  return `M${x},${baseline} V${top + s * r} Q${x},${top} ${x + r},${top} H${x + w - r} Q${x + w},${top} ${x + w},${top + s * r} V${baseline} Z`;
}

export type BarGroup = {
  key: string;
  /** Libellé court sous l'axe. */
  tick: string;
  /** Libellé complet (infobulle, lecteur d'écran). */
  title: string;
  values: bigint[];
  /** Lignes complémentaires de l'infobulle (ex. écart). */
  footer?: TooltipRow[];
};

const PLOT_HEIGHT = 180;
const MIN_BAND = 22;

/**
 * Colonnes groupées interactives sur une seule échelle (jamais deux axes) : survol ou
 * clavier (flèches, Début, Fin, Échap) → colonne mise en avant, autres atténuées,
 * infobulle avec les montants exacts. État actif contrôlable (synchronisation).
 */
export function GroupedBars({
  groups,
  seriesLabels,
  currency,
  locale,
  ariaLabel,
  emptyLabel,
  active: controlled,
  onActiveChange,
}: {
  groups: BarGroup[];
  seriesLabels: string[];
  currency: string;
  locale: Locale;
  ariaLabel: string;
  /** Message affiché quand toutes les valeurs sont nulles. */
  emptyLabel?: string;
  active?: number | null;
  onActiveChange?: (index: number | null) => void;
}) {
  const box = useRef<HTMLDivElement>(null);
  const scroller = useRef<HTMLDivElement>(null);
  const measured = useElementWidth(box);
  const [own, setOwn] = useState<number | null>(null);
  const active = controlled === undefined ? own : controlled;
  const setActive = (index: number | null) => {
    setOwn(index);
    onActiveChange?.(index);
  };

  const count = Math.max(groups.length, 1);
  const width = Math.max(measured, AXIS_LEFT + count * MIN_BAND + 8);
  // Libellés d'axe ancrés sur la dernière période (toujours étiquetée), un sur `every`.
  const band = (width - AXIS_LEFT - 8) / count;
  const gap = 2;
  const bar = Math.max(3, Math.min(18, (band * 0.7 - gap * (seriesLabels.length - 1)) / seriesLabels.length));
  const cluster = bar * seriesLabels.length + gap * (seriesLabels.length - 1);
  const axis = valueAxis(groups.flatMap((g) => g.values));
  const baseline = CHART_TOP + yPosition(0n, axis, PLOT_HEIGHT);
  const height = CHART_TOP + PLOT_HEIGHT + AXIS_BOTTOM;
  const every = Math.ceil(count / Math.max(1, Math.floor((width - AXIS_LEFT) / 56)));
  const shown = active === null ? undefined : groups[active];
  const centre = (i: number) => AXIS_LEFT + i * band + band / 2;
  const money = (v: bigint) => formatMoney(v, currency, locale);

  // Trop étroit pour tout afficher : la période la plus récente (à droite) reste visible.
  useEffect(() => {
    const node = scroller.current;
    if (node) node.scrollLeft = node.scrollWidth;
  }, [width]);

  return (
    <div ref={box} className="relative min-w-0">
      <div ref={scroller} className="overflow-x-auto">
        <svg
          width={width}
          height={height}
          viewBox={`0 0 ${width} ${height}`}
          role="group"
          aria-label={ariaLabel}
          tabIndex={0}
          onKeyDown={(event) => chartKeys(event, active, groups.length, setActive)}
          onBlur={() => setActive(null)}
          onPointerLeave={() => setActive(null)}
          className="focus-visible:ring-ring/50 block rounded-md outline-none focus-visible:ring-[3px]"
        >
          <ValueGrid ticks={axis.ticks} axis={axis} plotHeight={PLOT_HEIGHT} width={width} currency={currency} locale={locale} />
          {emptyLabel && groups.every((g) => g.values.every((v) => v === 0n)) ? (
            <EmptyOverlay x={AXIS_LEFT} width={width - AXIS_LEFT} label={emptyLabel} />
          ) : null}
          {groups.map((group, i) => {
            const x0 = centre(i) - cluster / 2;
            const dim = active !== null && active !== i;
            return (
              <g key={group.key} onPointerEnter={() => setActive(i)} onPointerDown={() => setActive(i)}>
                <rect
                  x={AXIS_LEFT + i * band}
                  y={CHART_TOP}
                  width={band}
                  height={PLOT_HEIGHT}
                  className={active === i ? "fill-muted/70" : "fill-transparent"}
                />
                {group.values.map((value, s) => {
                  const top = CHART_TOP + yPosition(value, axis, PLOT_HEIGHT);
                  const d = columnPath(x0 + s * (bar + gap), baseline, bar, top);
                  return d ? (
                    <path
                      key={s}
                      d={d}
                      className={`${SERIES[s % SERIES.length]?.fill ?? ""} motion-safe:transition-opacity motion-safe:duration-150 ${dim ? "opacity-35" : "opacity-100"}`}
                    />
                  ) : null;
                })}
                {(count - 1 - i) % every === 0 ? (
                  <text x={centre(i)} y={CHART_TOP + PLOT_HEIGHT + 17} textAnchor="middle" className={`text-[11px] ${active === i ? "fill-foreground font-medium" : "fill-muted-foreground"}`}>
                    {group.tick}
                  </text>
                ) : null}
              </g>
            );
          })}
        </svg>
      </div>
      {shown && active !== null ? (
        <ChartTooltip
          x={Math.min(centre(active), measured)}
          width={measured}
          title={shown.title}
          rows={seriesLabels.map((label, s) => ({ label, value: money(shown.values[s] ?? 0n), swatch: SERIES[s % SERIES.length]?.bg }))}
          footer={shown.footer}
        />
      ) : null}
      <p className="sr-only" aria-live="polite">
        {shown ? `${shown.title} : ${seriesLabels.map((label, s) => `${label} ${money(shown.values[s] ?? 0n)}`).join(", ")}${(shown.footer ?? []).map((row) => `, ${row.label} ${row.value}`).join("")}` : ""}
      </p>
    </div>
  );
}
