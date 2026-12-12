import type { components } from "@/lib/api/schema";
import type { fr } from "@/lib/i18n/fr";
import { interpolate } from "@/lib/i18n/interpolate";
import { cn } from "@/lib/utils";

export type Usage = components["schemas"]["UsageOut"];
export type UsageLabels = { [K in keyof typeof fr.usage]: string };

/** Consommation calculée par l'API : ici, seulement de la présentation. */
export function UsageTile({ label, usage, t, hint }: {
  label: string; usage: Usage; t: UsageLabels; hint?: string;
}) {
  const reached = !usage.exceeded && usage.remaining === 0;
  return (
    <div role="group" aria-label={label}
      className={cn("rounded-lg border p-3", usage.exceeded && "border-destructive")}>
      <p className="text-muted-foreground text-xs">{label}</p>
      <p className="text-xl font-semibold tabular-nums">
        {usage.limit === null
          ? interpolate(t.unlimited, { used: String(usage.used) })
          : interpolate(t.used, { used: String(usage.used), limit: String(usage.limit) })}
      </p>
      <p className="text-muted-foreground text-xs">
        {usage.remaining === null
          ? t.noLimit
          : interpolate(t.remaining, { count: String(usage.remaining) })}
      </p>
      {hint ? <p className="text-muted-foreground mt-1 text-xs">{hint}</p> : null}
      {usage.exceeded ? (
        <p className="text-destructive mt-2 text-sm font-medium">{t.exceeded}</p>
      ) : reached ? (
        <p className="mt-2 text-sm font-medium">{t.reached}</p>
      ) : null}
    </div>
  );
}
