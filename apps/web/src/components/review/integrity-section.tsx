import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import type { components } from "@/lib/api/schema";
import type { Dictionary } from "@/lib/i18n/server";
import { interpolate } from "@/lib/i18n/interpolate";
import { cn } from "@/lib/utils";

type Integrity = components["schemas"]["IntegrityOut"];

/** Contrôles dont les exemples désignent une écriture (lien vers sa fiche). */
const ENTRY_CHECKS = new Set(["balanced_entries", "line_amounts", "entry_dates"]);

/**
 * Contrôle d'intégrité de l'exercice (P2-08) : résultat de chaque contrôle, ses sources
 * et les premiers éléments en anomalie. Composant d'affichage, sans calcul.
 */
export function IntegritySection({
  result,
  companyId,
  labels,
}: {
  result: Integrity;
  companyId: string;
  labels: Dictionary["integrity"];
}) {
  const failed = result.checks.filter((c) => !c.ok);
  return (
    <section aria-labelledby="integrite-titre" className="mt-8 flex min-w-0 flex-col gap-3 rounded-xl border bg-card p-4 sm:p-6">
      <h2 id="integrite-titre" className="font-medium">
        {labels.title}
      </h2>
      <p className="text-muted-foreground text-sm">{labels.intro}</p>
      <p role="status" className={cn("text-sm font-medium", result.ok ? "text-success" : "text-destructive")}>
        {result.ok
          ? interpolate(labels.allOk, { n: result.checks.length })
          : interpolate(labels.failed, { n: failed.length })}
      </p>
      <ul className="divide-y rounded-lg border text-sm">
        {result.checks.map((check) => {
          const meta = labels.checks[check.check];
          return (
            <li key={check.check} className="flex flex-col gap-1 p-3">
              <div className="flex flex-wrap items-center gap-2">
                <Badge
                  variant="outline"
                  className={cn("border-transparent", check.ok ? "bg-success/10 text-success" : "bg-destructive/10 text-destructive")}
                >
                  {check.ok ? labels.ok : labels.anomaly}
                </Badge>
                <span className="font-medium">{meta.title}</span>
                {check.ok ? null : (
                  <span className="text-muted-foreground">{interpolate(labels.count, { n: check.count })}</span>
                )}
              </div>
              <p className="text-muted-foreground">{meta.body}</p>
              {check.samples.length > 0 ? (
                <ul aria-label={meta.title} className="ml-4 list-disc">
                  {check.samples.map((sample) => (
                    <li key={`${sample.id}-${sample.detail}`}>
                      {ENTRY_CHECKS.has(check.check) ? (
                        <Link href={`/dossiers/${companyId}/ecritures/${sample.id}`} className="underline-offset-4 hover:underline">
                          {sample.detail}
                        </Link>
                      ) : (
                        sample.detail
                      )}
                    </li>
                  ))}
                </ul>
              ) : null}
              {check.samples.length < check.count ? (
                <p className="text-muted-foreground text-xs">{interpolate(labels.shown, { shown: check.samples.length })}</p>
              ) : null}
              <p className="text-muted-foreground text-xs">{interpolate(labels.sources, { tables: check.sources.join(", ") })}</p>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
