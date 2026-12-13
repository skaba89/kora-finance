import { ArrowDownLeft, ArrowUpRight, Banknote, ChartNoAxesCombined, ReceiptText, Wallet } from "lucide-react";

import { KpiCard } from "@/components/kpi-card";
import type { CockpitKpiId } from "@/lib/cockpit";
import { cn } from "@/lib/utils";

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
  // Lot 13A : un nombre impair d'indicateurs laissait une carte isolée en fin de grille.
  // Le premier indicateur (trésorerie) occupe alors deux colonnes, sur une grille de 4 en xl.
  const featured = kpis.length % 2 === 1;
  return (
    <section
      aria-label={label}
      data-cockpit-block="kpis"
      data-kpi-layout={featured ? "featured" : "regular"}
      className={cn("grid min-w-0 gap-4 sm:grid-cols-2", featured ? "xl:grid-cols-4" : "xl:grid-cols-3")}
    >
      {kpis.map((id, index) => {
        const item = values[id];
        return (
          <div key={id} className={cn("min-w-0", featured && index === 0 && "sm:col-span-2")}>
            <KpiCard
              icon={ICONS[id]}
              label={item.label}
              value={item.value}
              hint={item.hint}
              href={item.href}
              negative={item.negative}
              primary={item.primary}
            />
          </div>
        );
      })}
    </section>
  );
}
