import { formatDateTime, formatMoney } from "@/lib/format";
import type { Locale } from "@/lib/i18n/config";
import type { fr } from "@/lib/i18n/fr";
import type { MappingRun } from "@/lib/import-mapping";

/** Traces des migrations : conservées après la purge des fichiers (24 heures). */
export function ImportMappingRuns({ runs, labels, locale }: {
  runs: MappingRun[];
  labels: typeof fr.imports;
  locale: Locale;
}) {
  const t = labels.assistant;
  const status = (run: MappingRun) =>
    run.cancelled_at ? t.runStatuses.cancelled : run.confirmed_at ? t.runStatuses.confirmed : t.runStatuses.prepared;
  return (
    <section aria-label={t.runs} className="mt-8 space-y-3">
      <h2 className="text-lg font-semibold">{t.runs}</h2>
      <p className="text-muted-foreground text-sm">{t.runsHint}</p>
      {runs.length === 0 ? (
        <p className="text-sm">{t.runsEmpty}</p>
      ) : (
        <ul className="space-y-2">
          {runs.map((run) => (
            <li key={run.id} className="space-y-1 rounded-lg border p-3 text-sm">
              <p className="font-medium">
                {t.kinds[run.kind]} — {status(run)}
              </p>
              <p className="tabular-nums">
                {t.runDate} {formatDateTime(run.created_at, locale)} · {labels.rows} : {run.source_rows} · {labels.entries} : {run.entries} ·{" "}
                {formatMoney(BigInt(run.debit), "GNF", locale)}
              </p>
              <p className="text-muted-foreground font-mono text-xs wrap-anywhere">
                {t.runSource} : {run.source_sha256}
              </p>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
