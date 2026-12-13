"use client";

import { formatDateTime, formatMoney } from "@/lib/format";
import type { Locale } from "@/lib/i18n/config";
import type { fr } from "@/lib/i18n/fr";
import { interpolate } from "@/lib/i18n/interpolate";
import { groupIssues, type Simulation } from "@/lib/import-mapping";

type Labels = typeof fr.imports.assistant;

function IssueList({ title, issues, total, labels: t }: {
  title: string;
  issues: Simulation["issues"];
  total: number;
  labels: Labels;
}) {
  if (issues.length === 0) return null;
  return (
    <section aria-label={title} className="space-y-2">
      <h3 className="font-semibold">{title}</h3>
      <ul className="space-y-2 text-sm">
        {groupIssues(issues).map(({ code, count, rows }) => (
          <li key={code} className="rounded-lg border p-3">
            <span className="font-medium">{t.codes[code] ?? code}</span>{" "}
            <span className="text-muted-foreground">
              ({count}) — {interpolate(t.issueRows, { rows: rows.join(", ") })}{count > rows.length ? ` ${t.issueMore}` : ""}
            </span>
          </li>
        ))}
      </ul>
      {total > issues.length ? (
        <p className="text-muted-foreground text-sm">{interpolate(t.issuesShown, { shown: issues.length, total })}</p>
      ) : null}
    </section>
  );
}

/** Étape « simulation » : rapprochement des totaux, anomalies et doublons. */
export function ImportAssistantSimulation({ simulation, locale, labels: t }: {
  simulation: Simulation;
  locale: Locale;
  labels: Labels;
}) {
  const money = (value: string) => formatMoney(BigInt(value), "GNF", locale);
  const totals = [
    [t.sourceTotal, simulation.source_debit, simulation.source_credit],
    [interpolate(t.ignoredTotal, { n: simulation.ignored_rows }), simulation.ignored_debit, simulation.ignored_credit],
    [t.targetTotal, simulation.target_debit, simulation.target_credit],
    [t.gap, simulation.gap_debit, simulation.gap_credit],
  ] as const;
  return (
    <div className="space-y-6">
      <p role="status" className={simulation.ready ? "text-success font-semibold" : "text-destructive font-semibold"}>
        {simulation.ready ? t.simulationReady : t.simulationBlocked}
      </p>
      <p className="text-sm">
        {interpolate(t.counts, { rows: simulation.source_rows, entries: simulation.entries, rejected: simulation.rejected_rows })}
      </p>
      <section aria-label={t.reconciliation} className="space-y-2">
        <h3 className="font-semibold">{t.reconciliation}</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-sm tabular-nums">
            <thead>
              <tr>
                <td className="p-2" />
                <th scope="col" className="p-2 text-right">{t.debit}</th>
                <th scope="col" className="p-2 text-right">{t.credit}</th>
              </tr>
            </thead>
            <tbody>
              {totals.map(([label, debit, credit]) => (
                <tr key={label} className="border-t">
                  <th scope="row" className="p-2 text-left font-normal">{label}</th>
                  <td className="p-2 text-right">{money(debit)}</td>
                  <td className="p-2 text-right">{money(credit)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {simulation.unreadable_amounts > 0 ? (
          <p className="text-destructive text-sm">{interpolate(t.unreadable, { n: simulation.unreadable_amounts })}</p>
        ) : null}
        {simulation.imbalance !== "0" ? (
          <p className="text-destructive text-sm">{interpolate(t.imbalance, { amount: money(simulation.imbalance) })}</p>
        ) : null}
      </section>
      {simulation.unbalanced_entries.length > 0 ? (
        <section aria-label={t.unbalanced} className="space-y-2">
          <h3 className="font-semibold">{t.unbalanced}</h3>
          <ul className="list-disc pl-5 text-sm">
            {simulation.unbalanced_entries.map(({ row, difference }) => (
              <li key={row}>{interpolate(t.unbalancedRow, { row, amount: money(difference) })}</li>
            ))}
          </ul>
        </section>
      ) : null}
      <IssueList title={t.issues} issues={simulation.issues} total={simulation.issue_count} labels={t} />
      <IssueList
        title={t.warnings}
        issues={simulation.warnings}
        total={simulation.warning_count - simulation.previous_imports.length}
        labels={t}
      />
      {simulation.previous_imports.length > 0 ? (
        <ul className="space-y-1 text-sm">
          {simulation.previous_imports.map((previous) => (
            <li key={previous.created_at}>
              {interpolate(t.previousImport, { date: formatDateTime(previous.confirmed_at, locale), entries: previous.entries })}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
