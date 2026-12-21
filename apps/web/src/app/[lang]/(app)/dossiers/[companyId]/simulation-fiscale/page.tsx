import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { RuleStatusBadge, type FiscalRuleStatus } from "@/components/fiscal/rule-status-badge";
import { PageHeader } from "@/components/page-header";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { DataTable } from "@/components/data-table";
import { api, read, toApiError } from "@/lib/api/server";
import type { components } from "@/lib/api/schema";
import { parseAmount, safeIntegerAmount } from "@/lib/amounts";
import { can, getCompany } from "@/lib/dal";
import { formatDate, formatMoney, formatRate } from "@/lib/format";
import { getDictionary } from "@/lib/i18n/server";

type RulesOut = components["schemas"]["FiscalRulesOut"];
type PayslipOut = components["schemas"]["PayslipSimulationOut"];
type AmountOut = components["schemas"]["AmountSimulationOut"];

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getDictionary();
  return { title: t.fiscalSimulation.title };
}

function pickString(value: string | string[] | undefined): string | undefined {
  return typeof value === "string" && value.trim() !== "" ? value : undefined;
}

/** Montant GNF saisi : chiffres seuls, puis entier JavaScript exact (null sinon). */
function amountOrNull(raw: string | undefined): number | null {
  if (raw === undefined) return null;
  const minor = parseAmount(raw, 0);
  return minor === null ? null : safeIntegerAmount(minor);
}

export default async function FiscalSimulationPage({
  params,
  searchParams,
}: PageProps<"/[lang]/dossiers/[companyId]/simulation-fiscale">) {
  const { companyId } = await params;
  const query = await searchParams;
  const [{ t, locale }, company] = await Promise.all([getDictionary(), getCompany(companyId)]);
  if (!can(company, "taxes:read")) notFound();

  const labels = t.fiscalSimulation;
  const statusLabels: Record<FiscalRuleStatus, string> = {
    sourced_official: labels.statusOfficial,
    sourced_secondary: labels.statusSecondary,
    unverified: labels.statusUnverified,
  };

  const on = pickString(query.on) ?? new Date().toISOString().slice(0, 10);
  const kind = pickString(query.kind) ?? "rules";
  const currency = company.company.currency;
  const money = (amount: string) => formatMoney(BigInt(amount), currency, locale);

  const client = await api();
  const rules = await read(
    client.GET("/api/v1/companies/{company_id}/fiscal/rules", {
      params: { path: { company_id: companyId }, query: { on } },
    }),
  );

  let payslip: PayslipOut | null = null;
  let vat: AmountOut | null = null;
  let corporate: AmountOut | null = null;
  let imf: AmountOut | null = null;
  let amountError: string | null = null;
  let simError: string | null = null;
  // Le registre est exprimé en GNF : aucune simulation pour un dossier tenu dans une
  // autre devise (l'API le refuse aussi), plutôt qu'un résultat faux présenté en XOF/EUR.
  const gnfCompany = currency === "GNF";
  const simulate = kind !== "rules" && gnfCompany;
  if (kind !== "rules" && !gnfCompany) simError = labels.currencyNotGnf.replace("{currency}", currency);

  if (simulate && kind === "payslip") {
    const gross = amountOrNull(pickString(query.gross));
    if (gross === null) amountError = labels.invalidAmount;
    else if (gross !== 0 || pickString(query.gross) === "0") {
      const result = await client.GET("/api/v1/companies/{company_id}/fiscal/simulate/payslip", {
        params: {
          path: { company_id: companyId },
          query: {
            gross: gross,
            on,
            apply_cnss_floor: pickString(query.apply_cnss_floor) === "1",
          },
        },
      });
      if (result.response.ok && result.data) payslip = result.data;
      else simError = toApiError(result.error, labels.disclaimer).detail;
    }
  }

  if (simulate && kind === "vat") {
    const base = amountOrNull(pickString(query.base));
    if (base === null) amountError = labels.invalidAmount;
    else {
      const result = await client.GET("/api/v1/companies/{company_id}/fiscal/simulate/vat", {
        params: {
          path: { company_id: companyId },
          query: {
            base: base,
            on,
            zero_rated: pickString(query.zero_rated) === "1",
          },
        },
      });
      if (result.response.ok && result.data) vat = result.data;
      else simError = toApiError(result.error, labels.disclaimer).detail;
    }
  }

  if (simulate && kind === "is") {
    const profit = amountOrNull(pickString(query.profit));
    const category = pickString(query.category) ?? "IS_TAUX_AUTRES";
    if (profit === null) amountError = labels.invalidAmount;
    else {
      const result = await client.GET("/api/v1/companies/{company_id}/fiscal/simulate/corporate-tax", {
        params: {
          path: { company_id: companyId },
          query: {
            profit: profit,
            category: category as "IS_TAUX_TELECOM_BANQUE_ASSURANCE_PETROLE" | "IS_TAUX_MINIER" | "IS_TAUX_AUTRES",
            on,
          },
        },
      });
      if (result.response.ok && result.data) corporate = result.data;
      else simError = toApiError(result.error, labels.disclaimer).detail;
    }
  }

  if (simulate && kind === "imf") {
    const prior = amountOrNull(pickString(query.prior_turnover));
    const size = pickString(query.size) ?? "moyenne";
    if (prior === null) amountError = labels.invalidAmount;
    else {
      const result = await client.GET("/api/v1/companies/{company_id}/fiscal/simulate/minimum-tax", {
        params: {
          path: { company_id: companyId },
          query: {
            prior_turnover: prior,
            size: size as "moyenne" | "grande",
            on,
          },
        },
      });
      if (result.response.ok && result.data) imf = result.data;
      else simError = toApiError(result.error, labels.disclaimer).detail;
    }
  }

  return (
    <>
      <PageHeader
        title={labels.title}
        subtitle={labels.subtitle}
        actions={<Badge variant="outline">{labels.simulationBadge}</Badge>}
      />
      <Alert className="mb-6 border-amber-300 bg-amber-50 text-amber-950 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-100">
        <AlertTitle>{labels.simulationBadge}</AlertTitle>
        <AlertDescription>{labels.disclaimer}</AlertDescription>
      </Alert>

      <form method="get" className="mb-6 flex flex-wrap items-end gap-3 rounded-xl border bg-card p-4">
        <input type="hidden" name="kind" value="rules" />
        <label className="grid gap-1 text-sm">
          {labels.onDate}
          <input
            name="on"
            type="date"
            required
            defaultValue={on}
            className="bg-background min-h-11 rounded-lg border px-3 text-base"
          />
        </label>
        <button type="submit" className="bg-primary text-primary-foreground min-h-11 rounded-lg px-4">
          {labels.showRules}
        </button>
      </form>

      <section className="mb-8 space-y-3" aria-labelledby="fiscal-rules-title">
        <h2 id="fiscal-rules-title" className="text-lg font-semibold">
          {labels.rulesTitle}
        </h2>
        {(rules as RulesOut).rules.length === 0 ? (
          <p role="status">{labels.rulesEmpty}</p>
        ) : (
          <DataTable label={labels.rulesTitle}>
            <TableHeader>
              <TableRow>
                <TableHead>{labels.code}</TableHead>
                <TableHead>{labels.label}</TableHead>
                <TableHead>{labels.status}</TableHead>
                <TableHead>{labels.effectiveFrom}</TableHead>
                <TableHead className="hidden md:table-cell">{labels.rate}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {(rules as RulesOut).rules.map((rule) => (
                <TableRow key={rule.code} data-rule={rule.code}>
                  <TableCell className="font-mono text-xs">{rule.code}</TableCell>
                  <TableCell className="whitespace-normal">
                    <p>{rule.label}</p>
                    <p className="text-muted-foreground text-xs">
                      {rule.usable_in_simulation ? labels.usableSimulation : labels.notUsableSimulation}
                      {" · "}
                      {rule.reviewed_for_emission ? labels.reviewed : labels.notReviewed}
                    </p>
                    {rule.notes ? <p className="text-muted-foreground mt-1 text-xs">{rule.notes}</p> : null}
                    <ul className="mt-1 space-y-0.5 text-xs">
                      {rule.sources.map((source) => (
                        <li key={`${rule.code}-${source.url}-${source.article}`}>
                          <a href={source.url} className="text-primary underline-offset-2 hover:underline" rel="noreferrer" target="_blank">
                            {source.title}
                          </a>
                          {source.article !== "—" ? ` — ${source.article}` : ""}
                          {source.page !== "—" ? ` (${source.page})` : ""}
                        </li>
                      ))}
                    </ul>
                  </TableCell>
                  <TableCell>
                    <RuleStatusBadge
                      status={rule.status as FiscalRuleStatus}
                      label={statusLabels[rule.status as FiscalRuleStatus]}
                    />
                  </TableCell>
                  <TableCell className="whitespace-normal text-sm">
                    {formatDate(rule.effective_from, locale)}
                    {" "}
                    {labels.effectiveTo}{" "}
                    {rule.effective_to ? formatDate(rule.effective_to, locale) : labels.ongoing}
                  </TableCell>
                  <TableCell className="hidden tabular-nums md:table-cell">
                    {rule.rate_bp !== null && rule.rate_bp !== undefined
                      ? formatRate(rule.rate_bp, locale)
                      : rule.brackets.length > 0
                        ? labels.progressiveSchedule
                        : "—"}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </DataTable>
        )}
      </section>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="text-base">{labels.payslipTitle}</CardTitle>
            <p className="text-muted-foreground text-sm">{labels.payslipHint}</p>
          </CardHeader>
          <CardContent className="space-y-4">
            <form method="get" className="grid gap-3">
              <input type="hidden" name="kind" value="payslip" />
              <input type="hidden" name="on" value={on} />
              <label className="grid gap-1 text-sm">
                {labels.gross} ({currency})
                <input
                  name="gross"
                  inputMode="numeric"
                  required
                  defaultValue={pickString(query.gross) ?? ""}
                  className="bg-background min-h-11 rounded-lg border px-3"
                />
              </label>
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" name="apply_cnss_floor" value="1" defaultChecked={pickString(query.apply_cnss_floor) === "1"} />
                {labels.applyFloor}
              </label>
              <button type="submit" className="bg-primary text-primary-foreground min-h-11 rounded-lg px-4">
                {labels.simulate}
              </button>
            </form>
            {kind === "payslip" && amountError ? <p role="alert">{amountError}</p> : null}
            {kind === "payslip" && simError ? <p role="alert">{simError}</p> : null}
            {payslip ? (
              <dl className="grid gap-2 text-sm" data-simulation="payslip">
                <div className="flex justify-between gap-3"><dt>{labels.cnssBase}</dt><dd className="tabular-nums">{money(payslip.cnss_base)}</dd></div>
                <div className="flex justify-between gap-3"><dt>{labels.cnssEmployee}</dt><dd className="tabular-nums">{money(payslip.cnss_employee)}</dd></div>
                <div className="flex justify-between gap-3"><dt>{labels.cnssEmployer}</dt><dd className="tabular-nums">{money(payslip.cnss_employer)}</dd></div>
                <div className="flex justify-between gap-3"><dt>{labels.rtsBase}</dt><dd className="tabular-nums">{money(payslip.rts_base)}</dd></div>
                <div className="flex justify-between gap-3"><dt>{labels.rts}</dt><dd className="tabular-nums">{money(payslip.rts)}</dd></div>
                <div className="flex justify-between gap-3"><dt>{labels.vf}</dt><dd className="tabular-nums">{money(payslip.vf)}</dd></div>
                <div className="flex justify-between gap-3 font-semibold"><dt>{labels.net}</dt><dd className="tabular-nums">{money(payslip.net)}</dd></div>
                <div className="flex justify-between gap-3 font-semibold"><dt>{labels.employerCost}</dt><dd className="tabular-nums">{money(payslip.employer_cost)}</dd></div>
                <p className="text-muted-foreground pt-2 text-xs">{labels.rulesUsed} : {payslip.rules_used.map((r) => r.code).join(", ")}</p>
              </dl>
            ) : kind === "payslip" && !amountError && !simError ? (
              <p role="status">{labels.noResult}</p>
            ) : null}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-base">{labels.vatTitle}</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <form method="get" className="grid gap-3">
              <input type="hidden" name="kind" value="vat" />
              <input type="hidden" name="on" value={on} />
              <label className="grid gap-1 text-sm">
                {labels.vatBase} ({currency})
                <input
                  name="base"
                  inputMode="numeric"
                  required
                  defaultValue={pickString(query.base) ?? ""}
                  className="bg-background min-h-11 rounded-lg border px-3"
                />
              </label>
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" name="zero_rated" value="1" defaultChecked={pickString(query.zero_rated) === "1"} />
                {labels.zeroRated}
              </label>
              <button type="submit" className="bg-primary text-primary-foreground min-h-11 rounded-lg px-4">
                {labels.simulate}
              </button>
            </form>
            {kind === "vat" && amountError ? <p role="alert">{amountError}</p> : null}
            {kind === "vat" && simError ? <p role="alert">{simError}</p> : null}
            {vat ? (
              <dl className="grid gap-2 text-sm" data-simulation="vat">
                <div className="flex justify-between gap-3"><dt>{labels.inputAmount}</dt><dd className="tabular-nums">{money(vat.input_amount)}</dd></div>
                <div className="flex justify-between gap-3 font-semibold"><dt>{labels.vatResult}</dt><dd className="tabular-nums">{money(vat.result)}</dd></div>
                <p className="text-muted-foreground text-xs">
                  {vat.rule_code} · <RuleStatusBadge status={vat.rule_status as FiscalRuleStatus} label={statusLabels[vat.rule_status as FiscalRuleStatus]} />
                </p>
              </dl>
            ) : null}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-base">{labels.isTitle}</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <form method="get" className="grid gap-3">
              <input type="hidden" name="kind" value="is" />
              <input type="hidden" name="on" value={on} />
              <label className="grid gap-1 text-sm">
                {labels.profit} ({currency})
                <input
                  name="profit"
                  inputMode="numeric"
                  required
                  defaultValue={pickString(query.profit) ?? ""}
                  className="bg-background min-h-11 rounded-lg border px-3"
                />
              </label>
              <label className="grid gap-1 text-sm">
                {labels.isCategory}
                <select
                  name="category"
                  defaultValue={pickString(query.category) ?? "IS_TAUX_AUTRES"}
                  className="bg-background min-h-11 rounded-lg border px-3"
                >
                  <option value="IS_TAUX_AUTRES">{labels.isOther}</option>
                  <option value="IS_TAUX_MINIER">{labels.isMining}</option>
                  <option value="IS_TAUX_TELECOM_BANQUE_ASSURANCE_PETROLE">{labels.isTelecom}</option>
                </select>
              </label>
              <button type="submit" className="bg-primary text-primary-foreground min-h-11 rounded-lg px-4">
                {labels.simulate}
              </button>
            </form>
            {kind === "is" && amountError ? <p role="alert">{amountError}</p> : null}
            {kind === "is" && simError ? <p role="alert">{simError}</p> : null}
            {corporate ? (
              <dl className="grid gap-2 text-sm" data-simulation="is">
                <div className="flex justify-between gap-3 font-semibold"><dt>{labels.isResult}</dt><dd className="tabular-nums">{money(corporate.result)}</dd></div>
                <p className="text-muted-foreground text-xs">
                  {corporate.rule_code} · <RuleStatusBadge status={corporate.rule_status as FiscalRuleStatus} label={statusLabels[corporate.rule_status as FiscalRuleStatus]} />
                </p>
              </dl>
            ) : null}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-base">{labels.imfTitle}</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <form method="get" className="grid gap-3">
              <input type="hidden" name="kind" value="imf" />
              <input type="hidden" name="on" value={on} />
              <label className="grid gap-1 text-sm">
                {labels.priorTurnover} ({currency})
                <input
                  name="prior_turnover"
                  inputMode="numeric"
                  required
                  defaultValue={pickString(query.prior_turnover) ?? ""}
                  className="bg-background min-h-11 rounded-lg border px-3"
                />
              </label>
              <label className="grid gap-1 text-sm">
                {labels.companySize}
                <select
                  name="size"
                  defaultValue={pickString(query.size) ?? "moyenne"}
                  className="bg-background min-h-11 rounded-lg border px-3"
                >
                  <option value="moyenne">{labels.sizeMedium}</option>
                  <option value="grande">{labels.sizeLarge}</option>
                </select>
              </label>
              <button type="submit" className="bg-primary text-primary-foreground min-h-11 rounded-lg px-4">
                {labels.simulate}
              </button>
            </form>
            {kind === "imf" && amountError ? <p role="alert">{amountError}</p> : null}
            {kind === "imf" && simError ? <p role="alert">{simError}</p> : null}
            {imf ? (
              <dl className="grid gap-2 text-sm" data-simulation="imf">
                <div className="flex justify-between gap-3 font-semibold"><dt>{labels.imfResult}</dt><dd className="tabular-nums">{money(imf.result)}</dd></div>
                <p className="text-muted-foreground text-xs">
                  {imf.rule_code} · <RuleStatusBadge status={imf.rule_status as FiscalRuleStatus} label={statusLabels[imf.rule_status as FiscalRuleStatus]} />
                </p>
              </dl>
            ) : null}
          </CardContent>
        </Card>
      </div>
    </>
  );
}
