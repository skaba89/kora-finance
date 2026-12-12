import { CircleCheck, CircleX } from "lucide-react";

import type { components } from "@/lib/api/schema";
import type { Locale } from "@/lib/i18n/config";
import { CHECKS, label } from "@/lib/payroll";

/** Réconciliations calculées par l'API : égalité attendue et montant constaté. */
export function PayrollChecks({ checks, locale, money }: { checks: components["schemas"]["PayrollCheckOut"][]; locale: Locale; money: (amount: string) => string }) {
  const title = locale === "en" ? "Reconciliation" : "Réconciliation";
  return (
    <section className="rounded-xl border p-4" aria-label={title}>
      <h2 className="mb-2 font-semibold">{title}</h2>
      <ul className="space-y-2 text-sm">
        {checks.map(check => (
          <li key={check.code} className="flex items-start gap-2" data-check={check.code} data-ok={check.ok}>
            {check.ok ? <CircleCheck aria-hidden className="mt-0.5 size-4 shrink-0 text-emerald-700 dark:text-emerald-400" /> : <CircleX aria-hidden className="text-destructive mt-0.5 size-4 shrink-0" />}
            <span className="min-w-0">
              {label(CHECKS, check.code, locale)}{" "}
              <span className="text-muted-foreground tabular-nums">
                {check.ok
                  ? `${locale === "en" ? "Matched:" : "Concordant :"} ${money(check.actual)}`
                  : `${locale === "en" ? "Mismatch:" : "Écart :"} ${money(check.expected)} / ${money(check.actual)}`}
              </span>
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
