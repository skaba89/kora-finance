import { CircleCheck, TriangleAlert } from "lucide-react";

import { DataTable } from "@/components/data-table";
import { Alert, AlertDescription } from "@/components/ui/alert";
import type { components } from "@/lib/api/schema";
import { formatMoney } from "@/lib/format";

type Report = components["schemas"]["AxisReportOut"];
type Margin = components["schemas"]["MarginOut"];

/** Marge par valeur d'un seul axe : montants de l'API, aucun calcul ici. */
export function AxisReport({ report, currency, english }: { report: Report; currency: string; english: boolean }) {
  const tr = (fr: string, en: string) => (english ? en : fr);
  const money = (amount: string) => formatMoney(BigInt(amount), currency, english ? "en" : "fr");
  const title = tr(`Marge par valeur de l'axe ${report.axis_code}`, `Margin by ${report.axis_code} value`);
  const rows: { id: string; code: string; label: string; amounts: Margin; strong?: boolean }[] = [
    ...report.rows.map(row => ({ id: row.value_id, code: row.code, label: row.label, amounts: row })),
    ...(report.other_values ? [{ id: "autres", code: "", label: tr("Autres valeurs (hors filtre)", "Other values (filtered out)"), amounts: report.other_values }] : []),
    { id: "non-ventile", code: "", label: tr("Non ventilé", "Unallocated"), amounts: report.unallocated },
    { id: "total", code: "", label: tr("Total de l'axe", "Axis total"), amounts: report.total, strong: true },
  ];
  const columns = [
    { key: "income", label: tr("Produits", "Income") },
    { key: "expenses", label: tr("Charges", "Expenses") },
    { key: "margin", label: tr("Marge", "Margin") },
  ] as const;

  const amounts = [report.ledger.income, report.ledger.expenses, report.total.income, report.total.expenses];
  const empty = amounts.every(amount => amount === "0") && report.rows.every(row => row.income === "0" && row.expenses === "0");
  return (
    <div className="space-y-3">
      {empty ? (
        <p role="status" className="text-muted-foreground">{tr("Aucun produit ni charge validé sur cette période.", "No posted income or expense in this period.")}</p>
      ) : (
        <>
          <ul className="divide-y rounded-xl border bg-card sm:hidden" aria-label={title}>
            {rows.map(row => (
              <li key={row.id} className={row.strong ? "bg-muted/40 p-3 text-sm font-semibold" : "p-3 text-sm"}>
                <p className="font-medium">{row.code && <span className="font-mono">{row.code} </span>}{row.label}</p>
                <dl className="mt-1 grid gap-1">
                  {columns.map(column => (
                    <div key={column.key} className="flex justify-between gap-2"><dt>{column.label}</dt><dd className="tabular-nums">{money(row.amounts[column.key])}</dd></div>
                  ))}
                </dl>
              </li>
            ))}
          </ul>
          <DataTable label={title} desktopOnly>
            <thead><tr><th scope="col">{tr("Code", "Code")}</th><th scope="col">{tr("Valeur", "Value")}</th>{columns.map(column => <th key={column.key} scope="col" className="text-right">{column.label}</th>)}</tr></thead>
            <tbody>
              {rows.map(row => (
                <tr key={row.id} className={row.strong ? "bg-muted/40 font-semibold" : undefined}>
                  <td className="font-mono">{row.code}</td><td>{row.label}</td>
                  {columns.map(column => <td key={column.key} className="text-right tabular-nums">{money(row.amounts[column.key])}</td>)}
                </tr>
              ))}
            </tbody>
          </DataTable>
        </>
      )}
      {report.reconciled ? (
        <p role="status" className="flex items-center gap-2 text-sm text-emerald-700 dark:text-emerald-400">
          <CircleCheck aria-hidden className="size-4 shrink-0" />
          {tr(`Rapproché du grand livre : marge ${money(report.ledger.margin)}.`, `Reconciled with the general ledger: margin ${money(report.ledger.margin)}.`)}
        </p>
      ) : (
        <Alert variant="destructive">
          <TriangleAlert aria-hidden />
          <AlertDescription>{tr(`Écart avec le grand livre : marge attendue ${money(report.ledger.margin)}, axe ${money(report.total.margin)}. N'utilisez pas ce rapport et signalez l'écart.`, `Difference with the general ledger: expected margin ${money(report.ledger.margin)}, axis ${money(report.total.margin)}. Do not use this report and report the difference.`)}</AlertDescription>
        </Alert>
      )}
    </div>
  );
}
