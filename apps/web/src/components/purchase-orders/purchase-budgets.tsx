import { DataTable } from "@/components/data-table";
import { ActionForm } from "@/components/forms/action-form";
import { Field, SelectField } from "@/components/forms/field";
import { InlineAction } from "@/components/forms/inline-action";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import {
  addPurchaseApprovalRuleAction,
  createPurchaseBudgetAction,
  deletePurchaseBudgetAction,
  updatePurchaseBudgetAction,
} from "@/lib/actions/purchase-budgets";
import { formatDate, formatMoney, formatRate } from "@/lib/format";
import { interpolate } from "@/lib/i18n/interpolate";
import type { getPurchaseApprovalRules, getPurchaseBudgets } from "@/lib/dal";
import type { Dictionary } from "./labels";

export type PurchaseBudgetsPage = Awaited<ReturnType<typeof getPurchaseBudgets>>;
export type PurchaseApprovalRules = Awaited<ReturnType<typeof getPurchaseApprovalRules>>;
type YearOption = { value: string; label: string };

function levelTone(level: string): "default" | "destructive" | "secondary" | "outline" {
  if (level === "exceeded") return "destructive";
  if (level === "alert") return "outline";
  return "secondary";
}

/** Budgets et consommation : montants en chaînes de chiffres, formatés en BigInt. */
export function PurchaseBudgetsCard({
  companyId,
  budgets,
  years,
  openYears,
  currency,
  manage,
  t,
}: {
  companyId: string;
  budgets: PurchaseBudgetsPage;
  /** Tous les exercices (libellés du tableau). */
  years: YearOption[];
  /** Exercices ouverts : seuls à recevoir un nouveau budget. */
  openYears: YearOption[];
  currency: string;
  manage: boolean;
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
      </CardHeader>
      <CardContent className="space-y-6">
        {budgets.items.length === 0 ? (
          <p className="text-muted-foreground text-sm">{pb.empty}</p>
        ) : (
          <DataTable label={pb.listTitle}>
            <TableHeader>
              <TableRow>
                <TableHead>{pb.columns.label}</TableHead>
                <TableHead className="hidden sm:table-cell">{pb.columns.year}</TableHead>
                <TableHead className="text-right">{pb.columns.amount}</TableHead>
                <TableHead className="hidden text-right sm:table-cell">{pb.columns.committed}</TableHead>
                <TableHead className="hidden text-right sm:table-cell">{pb.columns.pending}</TableHead>
                <TableHead className="text-right">{pb.columns.available}</TableHead>
                <TableHead>{pb.columns.level}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {budgets.items.map((budget) => (
                <TableRow key={budget.id}>
                  <TableCell>
                    <div className="font-medium">{budget.label}</div>
                    {manage ? (
                      <div className="mt-2 flex flex-wrap items-end gap-2">
                        <ActionForm
                          action={updatePurchaseBudgetAction.bind(null, companyId, budget.id)}
                          className="flex flex-wrap items-end gap-2"
                          submitLabel={pb.save}
                          pendingLabel={t.common.pending}
                          variant="outline"
                        >
                          <Field
                            label={pb.newAmount}
                            name="amount_ht"
                            id={`budget-montant-${budget.id}`}
                            type="number"
                            min="0"
                            defaultValue={budget.amount_ht}
                            className="min-h-11 w-36"
                          />
                        </ActionForm>
                        <InlineAction
                          action={deletePurchaseBudgetAction.bind(null, companyId, budget.id)}
                          confirm={pb.confirmRemove}
                          label={pb.remove}
                          pendingLabel={t.common.pending}
                          variant="ghost"
                        />
                      </div>
                    ) : null}
                  </TableCell>
                  <TableCell className="hidden sm:table-cell">{yearLabel.get(budget.fiscal_year_id) ?? "—"}</TableCell>
                  <TableCell className="text-right tabular-nums">{money(budget.amount_ht)}</TableCell>
                  <TableCell className="hidden text-right tabular-nums sm:table-cell">{money(budget.committed_ht)}</TableCell>
                  <TableCell className="hidden text-right tabular-nums sm:table-cell">{money(budget.pending_ht)}</TableCell>
                  <TableCell className="text-right tabular-nums">{money(budget.available_ht)}</TableCell>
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
        {manage && openYears.length > 0 ? (
          <div className="rounded-md border p-4">
            <h3 className="mb-3 text-sm font-semibold">{pb.createTitle}</h3>
            <ActionForm
              action={createPurchaseBudgetAction.bind(null, companyId)}
              className="grid gap-4 sm:grid-cols-3"
              submitLabel={pb.create}
              pendingLabel={t.common.pending}
              resetOnSuccess
            >
              <SelectField label={pb.fiscalYear} name="fiscal_year_id" id="budget-exercice" required options={openYears} />
              <Field label={pb.label} name="label" id="budget-libelle" required maxLength={100} />
              <Field label={pb.amount} name="amount_ht" id="budget-montant" type="number" min="0" required />
            </ActionForm>
          </div>
        ) : null}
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
