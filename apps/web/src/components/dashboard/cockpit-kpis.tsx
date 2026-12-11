import { ArrowDownLeft, ArrowUpRight, Banknote, ChartNoAxesCombined, ReceiptText, Wallet } from "lucide-react";

import { KpiCard } from "@/components/kpi-card";
import type { CockpitKpiId } from "@/lib/cockpit";

export type CockpitKpiValues = Record<
  CockpitKpiId,
  { label: string; value: string; hint?: string; href?: string; negative?: boolean; primary?: boolean }
>;

const ICONS = {
  treasury: Wallet,
  revenue: ArrowDownLeft,
  expenses: ArrowUpRight,
  result: ChartNoAxesCombined,
  receivables: Banknote,
  payables: ReceiptText,
  netPosition: ChartNoAxesCombined,
} as const;

/** Grille KPI du cockpit : valeurs déjà formatées, aucun calcul monétaire. */
export function CockpitKpis({
  kpis,
  values,
  label,
}: {
  kpis: readonly CockpitKpiId[];
  values: CockpitKpiValues;
  label: string;
}) {
  if (kpis.length === 0) return null;
  return (
    <section aria-label={label} data-cockpit-block="kpis" className="grid min-w-0 gap-4 sm:grid-cols-2 xl:grid-cols-3">
      {kpis.map((id) => {
        const item = values[id];
        return (
          <KpiCard
            key={id}
            icon={ICONS[id]}
            label={item.label}
            value={item.value}
            hint={item.hint}
            href={item.href}
            negative={item.negative}
            primary={item.primary}
          />
        );
      })}
    </section>
  );
}
