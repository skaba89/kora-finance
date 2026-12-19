import Link from "next/link";
import { ArrowUpRight } from "lucide-react";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { SteeringItem, Tone } from "@/lib/steering";
import { cn } from "@/lib/utils";

const TONES: Record<Tone, string> = {
  danger: "border-red-300 bg-red-50 dark:border-red-800 dark:bg-red-950/60",
  warning: "border-amber-300 bg-amber-50 dark:border-amber-700 dark:bg-amber-950/60",
  ok: "border-emerald-300 bg-emerald-50 dark:border-emerald-800 dark:bg-emerald-950/60",
  neutral: "",
};

/** Panneau « Pilotage » (L13) : composant de présentation, données déjà calculées. */
export function SteeringPanel({ items, english }: { items: SteeringItem[]; english: boolean }) {
  if (items.length === 0) return null;
  const titles: Record<SteeringItem["id"], string> = english
    ? { budgets: "Budgets on track", engagements: "Budgets within commitments", recouvrement: "Collection (DSO)", fournisseurs: "Supplier payables (DPO)", marge: "Commercial margin", bfr: "Working capital need", analytique: "Allocated lines", immobilisations: "Fixed assets" }
    : { budgets: "Budgets conformes", engagements: "Budgets sous le seuil d'engagement", recouvrement: "Recouvrement (DSO)", fournisseurs: "Dettes fournisseurs (DPO)", marge: "Marge commerciale", bfr: "Besoin en fonds de roulement", analytique: "Lignes ventilées", immobilisations: "Immobilisations" };
  const heading = english ? "Steering" : "Pilotage";
  return (
    <Card role="region" aria-labelledby="steering-title" data-cockpit-block="steering">
      <CardHeader>
        <CardTitle id="steering-title" className="text-base">
          {heading}
        </CardTitle>
        <p className="text-muted-foreground text-sm">
          {english ? "Budgets, purchase commitments, customer collection, supplier payables, commercial margin, working capital need, cost accounting and fixed assets for the current fiscal year. Margin and working capital need come from the SYSCOHADA statement lines (account mapping to be validated by a Guinean chartered accountant)." : "Budgets, engagements d'achats, recouvrement clients, dettes fournisseurs, marge commerciale, besoin en fonds de roulement, comptabilité analytique et immobilisations de l'exercice en cours. Marge et BFR viennent des postes SYSCOHADA des états (affectation des comptes à valider par un expert-comptable guinéen)."}
        </p>
      </CardHeader>
      <CardContent>
        <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {items.map(item => (
            <li key={item.id} data-steering={item.id} data-tone={item.tone}>
              <Link
                href={item.href}
                className={cn(
                  "hover:bg-accent flex h-full flex-col gap-1 rounded-lg border p-3 outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
                  TONES[item.tone],
                )}
              >
                <span className="text-muted-foreground flex items-center justify-between text-sm">
                  {titles[item.id]}
                  <ArrowUpRight aria-hidden className="size-4" />
                </span>
                <span className="text-xl font-semibold tabular-nums">{item.value}</span>
                <span className="text-sm">{item.message}</span>
              </Link>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}
