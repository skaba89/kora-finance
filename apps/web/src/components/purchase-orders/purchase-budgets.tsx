import Link from "next/link";

import { DataTable } from "@/components/data-table";
import { ActionForm } from "@/components/forms/action-form";
import { Field } from "@/components/forms/field";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { addPurchaseApprovalRuleAction } from "@/lib/actions/purchase-budgets";
import { formatDate, formatMoney, formatRate } from "@/lib/format";
import { interpolate } from "@/lib/i18n/interpolate";
import type { getPurchaseApprovalRules, getPurchaseBudgetCommitments } from "@/lib/dal";
import type { Dictionary } from "./labels";

export type PurchaseBudgetCommitments = Awaited<ReturnType<typeof getPurchaseBudgetCommitments>>;
export type PurchaseApprovalRules = Awaited<ReturnType<typeof getPurchaseApprovalRules>>;
type YearOption = { value: string; label: string };

function levelTone(level: string): "default" | "destructive" | "secondary" | "outline" {
  if (level === "exceeded") return "destructive";
  if (level === "alert") return "outline";
  return "secondary";
}

/** Libellé d'un budget de charges dans les listes des achats : « compte – libellé ». */
export function budgetLabel(item: { account_number: string; account_label: string }): string {
  return `${item.account_number} – ${item.account_label}`;
}

/** Engagements des bons sur les budgets de charges (V07), en lecture : montants en
 * chaînes de chiffres, formatés en BigInt. Les budgets se créent et se révisent dans
 * l'écran Budgets (saisie comptable). */
export function PurchaseBudgetsCard({
  companyId,
  budgets,
  years,
  currency,
  t,
}: {
  companyId: string;
  budgets: PurchaseBudgetCommitments;
  /** Tous les exercices (libellés du tableau). */
  years: YearOption[];
  currency: string;
  t: Dictionary;
}) {
  const pb = t.purchaseBudgets;
  const money = (value: string) => formatMoney(BigInt(value), currency);
  const yearLabel = new Map(years.map((year) => [year.value, year.label]));
  return (
    <Card id="budgets">
      <CardHeader>
        <CardTitle>{pb.listTitle}</CardTitle>
        <p className="text-muted-foreground text-sm">
          {interpolate(pb.alertThreshold, { rate: formatRate(budgets.budget_alert_bp) })}
        </p>
        <p className="text-sm">
          <Link
            href={`/dossiers/${companyId}/budgets`}
            className="text-primary underline-offset-4 hover:underline"
          >
            {pb.manageInBudgets}
          </Link>
        </p>
      </CardHeader>
      <CardContent>
        {budgets.items.length === 0 ? (
          <p className="text-muted-foreground text-sm">{pb.empty}</p>
        ) : (
          <DataTable label={pb.listTitle}>
            <TableHeader>
              <TableRow>
                <TableHead>{pb.columns.label}</TableHead>
                <TableHead className="hidden sm:table-cell">{pb.columns.year}</TableHead>
                <TableHead className="text-right">{pb.columns.amount}</TableHead>
                <TableHead className="hidden text-right sm:table-cell">{pb.columns.actual}</TableHead>
                <TableHead className="hidden text-right sm:table-cell">{pb.columns.committed}</TableHead>
                <TableHead className="hidden text-right sm:table-cell">{pb.columns.pending}</TableHead>
                <TableHead className="text-right">{pb.columns.available}</TableHead>
                <TableHead>{pb.columns.level}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {budgets.items.map((budget) => (
                <TableRow key={budget.budget_id}>
                  <TableCell className="font-medium">{budgetLabel(budget)}</TableCell>
                  <TableCell className="hidden sm:table-cell">{yearLabel.get(budget.fiscal_year_id) ?? "—"}</TableCell>
                  <TableCell className="text-right tabular-nums">{money(budget.amount)}</TableCell>
                  <TableCell className="hidden text-right tabular-nums sm:table-cell">{money(budget.actual)}</TableCell>
                  <TableCell className="hidden text-right tabular-nums sm:table-cell">{money(budget.committed)}</TableCell>
                  <TableCell className="hidden text-right tabular-nums sm:table-cell">{money(budget.pending)}</TableCell>
                  <TableCell className="text-right tabular-nums">{money(budget.available)}</TableCell>
                  <TableCell>
                    <Badge variant={levelTone(budget.level)}>
                      {pb.levels[budget.level]}
                      {budget.consumption_bp != null ? ` · ${formatRate(budget.consumption_bp)}` : ""}
                    </Badge>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </DataTable>
        )}
      </CardContent>
    </Card>
  );
}

/** Règles d'approbation datées : version en vigueur, historique, nouvelle version. */
export function PurchaseApprovalRulesCard({
  companyId,
  rules,
  currency,
  manage,
  today,
  t,
}: {
  companyId: string;
  rules: PurchaseApprovalRules;
  currency: string;
  manage: boolean;
  today: string;
  t: Dictionary;
}) {
  const pb = t.purchaseBudgets;
  const threshold = (value: string | null) =>
    value == null ? pb.noThreshold : formatMoney(BigInt(value), currency);
  return (
    <Card id="regles" className="mt-6 scroll-mt-4">
      <CardHeader>
        <CardTitle>{pb.rulesTitle}</CardTitle>
        <p className="text-muted-foreground text-sm">{pb.rulesIntro}</p>
      </CardHeader>
      <CardContent className="space-y-6">
        {rules.current ? (
          <dl className="grid gap-3 sm:grid-cols-3">
            <div>
              <dt className="text-muted-foreground text-xs">{pb.currentRule} — {pb.effectiveFrom}</dt>
              <dd className="text-sm">{formatDate(rules.current.effective_from)}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground text-xs">{pb.threshold}</dt>
              <dd className="text-sm">{threshold(rules.current.dual_approval_threshold_ttc)}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground text-xs">{pb.alert}</dt>
              <dd className="text-sm">{formatRate(rules.current.budget_alert_bp)}</dd>
            </div>
          </dl>
        ) : (
          <p className="text-sm">{interpolate(pb.noRule, { rate: formatRate(rules.default_budget_alert_bp) })}</p>
        )}
        {rules.items.length > 0 ? (
          <DataTable label={pb.history}>
            <TableHeader>
              <TableRow>
                <TableHead>{pb.effectiveFrom}</TableHead>
                <TableHead>{pb.threshold}</TableHead>
                <TableHead>{pb.alert}</TableHead>
                <TableHead className="hidden sm:table-cell">{pb.note}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rules.items.map((rule) => (
                <TableRow key={rule.id}>
                  <TableCell>{formatDate(rule.effective_from)}</TableCell>
                  <TableCell className="tabular-nums">{threshold(rule.dual_approval_threshold_ttc)}</TableCell>
                  <TableCell>{formatRate(rule.budget_alert_bp)}</TableCell>
                  <TableCell className="hidden sm:table-cell">{rule.note ?? "—"}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </DataTable>
        ) : null}
        {manage ? (
          <div className="rounded-md border p-4">
            <h3 className="mb-3 text-sm font-semibold">{pb.addRuleTitle}</h3>
            <ActionForm
              action={addPurchaseApprovalRuleAction.bind(null, companyId)}
              className="grid gap-4 sm:grid-cols-2"
              submitLabel={pb.addRule}
              pendingLabel={t.common.pending}
            >
              <Field label={pb.effectiveFrom} name="effective_from" id="regle-date" type="date" min={today} defaultValue={today} required />
              <Field label={pb.thresholdField} name="dual_approval_threshold_ttc" id="regle-seuil" type="number" min="1" />
              <Field label={pb.alertField} name="budget_alert_percent" id="regle-alerte" inputMode="decimal" defaultValue="80" required />
              <Field label={pb.note} name="note" id="regle-note" maxLength={500} />
            </ActionForm>
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}
