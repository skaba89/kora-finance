import { Badge } from "@/components/ui/badge";
import type { components } from "@/lib/api/schema";
import { formatDateTime } from "@/lib/format";
import type { Dictionary } from "@/lib/i18n/server";
import { interpolate } from "@/lib/i18n/interpolate";
import type { Locale } from "@/lib/i18n/config";
import { cn } from "@/lib/utils";

type Run = components["schemas"]["IntegrityRunOut"];

/** Historique des passages du contrôle d'intégrité (P2-08b). Affichage seul, sans calcul. */
export function IntegrityHistory({
  runs,
  labels,
  locale,
}: {
  runs: Run[];
  labels: Dictionary["integrity"];
  locale: Locale;
}) {
  const h = labels.history;
  if (runs.length === 0) return <p className="text-muted-foreground text-sm">{h.none}</p>;
  return (
    <ul aria-label={h.label} className="divide-y rounded-lg border text-sm">
      {runs.map((run) => (
        <li key={run.id} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 p-3">
          <span className="tabular-nums">{formatDateTime(run.created_at, locale)}</span>
          <span className="text-muted-foreground">{run.origin === "scheduled" ? h.scheduled : h.manual}</span>
          <Badge
            variant="outline"
            className={cn("border-transparent", run.ok ? "bg-success/10 text-success" : "bg-destructive/10 text-destructive")}
          >
            {run.ok ? labels.ok : interpolate(h.anomalies, { n: run.anomaly_count })}
          </Badge>
        </li>
      ))}
    </ul>
  );
}
