import { notFound } from "next/navigation";
import { api, read } from "@/lib/api/server";
import { can, getActiveAccounts, getCompany, getFiscalYears } from "@/lib/dal";
import { getDictionary } from "@/lib/i18n/server";
import { currencyDecimals, formatMoney } from "@/lib/format";
import { pickFiscalYear } from "@/lib/periods";
import { createBudgetAction, phaseBudgetAction, reviseBudgetAction } from "@/lib/actions/budgets";
import { DataTable } from "@/components/data-table";
import { ActionForm } from "@/components/forms/action-form";
import { PageHeader } from "@/components/page-header";
import { ExportLinks } from "@/components/ledger/export-links";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export default async function BudgetPage({ params, searchParams }: PageProps<"/[lang]/dossiers/[companyId]/budgets">) {
  const { companyId } = await params;
  const query = await searchParams;
  const [company, { locale }] = await Promise.all([getCompany(companyId), getDictionary()]);
  if (!can(company, "entries:read") || !can(company, "fiscal_years:read")) notFound();
  const years = await getFiscalYears(companyId);
  const year = pickFiscalYear(years, typeof query.exercice === "string" ? query.exercice : undefined, new Date().toISOString().slice(0, 10));
  const tr = (fr: string, en: string) => locale === "en" ? en : fr;
  const title = tr("Suivi budgétaire", "Budget monitoring");
  if (!year) return <><PageHeader title={title} /><p>{tr("Aucun exercice disponible.", "No fiscal year available.")}</p></>;
  const client = await api();
  const [rows, monthly] = await Promise.all([
    read(client.GET("/api/v1/companies/{company_id}/budget-actuals", {
      params: { path: { company_id: companyId }, query: { fiscal_year_id: year.id } },
    })),
    read(client.GET("/api/v1/companies/{company_id}/budget-actuals/monthly", {
      params: { path: { company_id: companyId }, query: { fiscal_year_id: year.id } },
    })),
  ]);
  const filter = query.filtre === "exceeded" || query.filtre === "ahead" ? query.filtre : "all";
  const visibleRows = filter === "all" ? rows : rows.filter(row => row.pace === filter);
  const decimals = currencyDecimals(company.company.currency);
  const english = locale === "en";
  const numbers = new Map(rows.map(row => [row.account_id, row.number]));
  const phasing = new Map(monthly.rows.map(row => [row.budget_id, row]));
  const paceLabel = {
    exceeded: [tr("Dépassé", "Over budget"), "border-red-300 bg-red-50 text-red-800 dark:border-red-800 dark:bg-red-950 dark:text-red-200"],
    ahead: [tr("Rythme élevé", "Ahead of pace"), "border-amber-300 bg-amber-50 text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-200"],
    on_track: [tr("Conforme", "On track"), "border-emerald-300 bg-emerald-50 text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950 dark:text-emerald-200"],
  } as const;
  const exceededCount = rows.filter(row => row.pace === "exceeded").length;
  const aheadCount = rows.filter(row => row.pace === "ahead").length;
  const revisable = year.status === "OPEN" && can(company, "entries:write");
  const writable = year.status === "OPEN" && can(company, "entries:write") && can(company, "accounts:read");
  const accounts = writable
    ? (await getActiveAccounts(companyId)).filter(account => account.number.startsWith("6") && !rows.some(row => row.account_id === account.id))
    : [];
  const money = (amount: bigint) => formatMoney(amount, company.company.currency, locale);
  const budget = rows.reduce((total, row) => total + BigInt(row.budget), 0n);
  const actual = rows.reduce((total, row) => total + BigInt(row.actual), 0n);
  return (
    <>
      <PageHeader title={title} subtitle={tr("Charges comptabilisées sur les comptes budgétés", "Posted expenses on budgeted accounts")} />
      <form className="mb-4 flex flex-wrap items-end gap-3" method="get">
        <label className="grid gap-1 text-sm">
          {tr("Exercice", "Fiscal year")}
          <select name="exercice" defaultValue={year.id} className="bg-background min-h-11 rounded-lg border px-3 text-base">
            {years.map(item => <option key={item.id} value={item.id}>{item.start_date} — {item.end_date}</option>)}
          </select>
        </label>
        <label className="grid gap-1 text-sm">
          {tr("Priorité", "Priority")}
          <select name="filtre" defaultValue={filter} className="bg-background min-h-11 rounded-lg border px-3 text-base">
            <option value="all">{tr("Tous les budgets", "All budgets")}</option>
            <option value="exceeded">{tr("Budgets dépassés", "Over budget")}</option>
            <option value="ahead">{tr("Rythme élevé", "Ahead of pace")}</option>
          </select>
        </label>
        <button className="bg-primary text-primary-foreground min-h-11 rounded-lg px-4" type="submit">{tr("Afficher", "Show")}</button>
      </form>
      {rows.length > 0 && (
        <div className="mb-4 flex flex-wrap items-center gap-2 text-sm">
          <span className="text-muted-foreground">{tr("Exporter le suivi budgétaire", "Export budget monitoring")}</span>
          <ExportLinks companyId={companyId} kind="budget" fiscalYearId={year.id} label={tr("Exporter le suivi budgétaire", "Export budget monitoring")} />
        </div>
      )}
      {writable && accounts.length > 0 && (
        <Card className="mb-4">
          <CardHeader><CardTitle>{tr("Créer un budget", "Create a budget")}</CardTitle></CardHeader>
          <CardContent>
            <ActionForm action={createBudgetAction.bind(null, companyId, year.id, decimals, english)} submitLabel={tr("Enregistrer le budget", "Save budget")} pendingLabel={tr("Enregistrement…", "Saving…")} resetOnSuccess>
              <label className="grid gap-1 text-sm">
                {tr("Compte de charges", "Expense account")}
                <select name="account_id" required defaultValue="" className="bg-background min-h-11 min-w-0 rounded-lg border px-3">
                  <option value="" disabled>{tr("Sélectionner un compte", "Select an account")}</option>
                  {accounts.map(account => <option key={account.id} value={account.id}>{account.number} — {account.label}</option>)}
                </select>
              </label>
              <label className="grid gap-1 text-sm">
                {tr("Montant annuel", "Annual amount")} ({company.company.currency})
                <input name="amount" inputMode="numeric" maxLength={30} required className="bg-background min-h-11 rounded-lg border px-3" />
              </label>
            </ActionForm>
          </CardContent>
        </Card>
      )}
      <section className="grid gap-3 sm:grid-cols-3" aria-label={title}>
        {([[tr("Budget", "Budget"), budget], [tr("Réalisé", "Actual"), actual], [tr("Disponible", "Remaining"), budget - actual]] as [string, bigint][]).map(([label, amount]) => (
          <Card key={String(label)}>
            <CardHeader><CardTitle className="text-sm">{String(label)}</CardTitle></CardHeader>
            <CardContent className="wrap-anywhere text-xl font-semibold tabular-nums">{money(BigInt(amount))}</CardContent>
          </Card>
        ))}
      </section>
      {(exceededCount > 0 || aheadCount > 0) && (
        <div role="alert" className="mt-4 rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-100">
          {exceededCount > 0 && <p>{tr(`${exceededCount} budget(s) dépassé(s).`, `${exceededCount} budget(s) exceeded.`)}</p>}
          {aheadCount > 0 && <p>{tr(`${aheadCount} budget(s) consommé(s) plus vite que prévu à date.`, `${aheadCount} budget(s) used faster than planned to date.`)}</p>}
        </div>
      )}
      <section className="mt-4 space-y-3">
        {rows.length === 0 && <p role="status">{tr("Aucun budget enregistré pour cet exercice.", "No budgets recorded for this fiscal year.")}</p>}
        {filter !== "all" && <p role="status" className="text-muted-foreground text-sm">{tr(`${visibleRows.length} budget(s) affiché(s) sur ${rows.length}. Les totaux restent globaux.`, `${visibleRows.length} of ${rows.length} budgets shown. Totals remain unfiltered.`)}</p>}
        {visibleRows.map(row => (
          <Card key={row.account_id} data-budget={row.number}>
            <CardHeader>
              <CardTitle className="flex flex-wrap items-center gap-2 text-base">
                {tr("Compte", "Account")} {row.number}
                <span className={`rounded-full border px-2 py-0.5 text-xs font-medium ${paceLabel[row.pace][1]}`}>{paceLabel[row.pace][0]}</span>
                {row.revision > 0 && <span className="text-muted-foreground text-xs font-normal">{tr(`Révision ${row.revision}`, `Revision ${row.revision}`)}</span>}
                <span className="text-muted-foreground text-xs font-normal">{row.phasing_version > 0 ? tr(`Profil saisonnier ${row.phasing_version}`, `Seasonal profile ${row.phasing_version}`) : tr("Répartition linéaire", "Linear spread")}</span>
              </CardTitle>
            </CardHeader>
            <CardContent>
              {/* L04 : l'engagé (bons de commande approuvés non encore comptabilisés) s'affiche à côté du réalisé. */}
              <dl className="grid gap-2 sm:grid-cols-3">
                {([[tr("Budget", "Budget"), row.budget], [tr("Budget à date", "Budget to date"), row.prorata_budget], [tr("Réalisé", "Actual"), row.actual], [tr("Engagé (bons de commande)", "Committed (purchase orders)"), row.committed], [tr("Disponible", "Remaining"), row.remaining], [tr("Disponible après engagements", "Remaining after commitments"), row.available]] as [string, string][]).map(([label, amount]) => (
                  <div key={label}><dt className="text-muted-foreground text-sm">{label}</dt><dd className="wrap-anywhere font-medium tabular-nums">{money(BigInt(amount))}</dd></div>
                ))}
              </dl>
              {revisable && (
                <details className="mt-3">
                  <summary className="text-primary cursor-pointer text-sm font-medium">{tr("Réviser ce budget", "Revise this budget")}</summary>
                  <div className="mt-3">
                    <ActionForm action={reviseBudgetAction.bind(null, companyId, row.budget_id, row.revision, decimals, english)} submitLabel={tr("Enregistrer la révision", "Save revision")} pendingLabel={tr("Enregistrement…", "Saving…")}>
                      <div className="grid gap-3 sm:grid-cols-2">
                        <label className="grid gap-1 text-sm">
                          {tr("Nouveau montant annuel", "New annual amount")} ({company.company.currency})
                          <input name="amount" inputMode="numeric" maxLength={30} required className="bg-background min-h-11 rounded-lg border px-3" />
                        </label>
                        <label className="grid gap-1 text-sm">
                          {tr("Motif (conservé dans l'audit)", "Reason (kept in the audit log)")}
                          <input name="reason" minLength={3} maxLength={500} required className="bg-background min-h-11 rounded-lg border px-3" />
                        </label>
                      </div>
                    </ActionForm>
                  </div>
                </details>
              )}
              {revisable && (
                <details className="mt-3">
                  <summary className="text-primary cursor-pointer text-sm font-medium">{tr("Répartir par mois (saisonnalité)", "Spread by month (seasonality)")}</summary>
                  <div className="mt-3">
                    <p className="text-muted-foreground mb-3 text-sm">{tr("Poids relatifs : le budget est réparti au prorata, à l'unité près. Exemple : 2 en décembre et 1 ailleurs double la part de décembre.", "Relative weights: the budget is spread pro rata, to the unit. Example: 2 in December and 1 elsewhere doubles December's share.")}</p>
                    <ActionForm action={phaseBudgetAction.bind(null, companyId, row.budget_id, row.phasing_version, monthly.months.length, english)} submitLabel={tr("Enregistrer le profil", "Save profile")} pendingLabel={tr("Enregistrement…", "Saving…")}>
                      <div className="grid grid-cols-3 gap-3 sm:grid-cols-4 lg:grid-cols-6">
                        {monthly.months.map((month, index) => (
                          <label key={month} className="grid gap-1 text-sm">
                            {tr(`Poids ${month}`, `Weight ${month}`)}
                            <input name={`poids_${index}`} inputMode="numeric" pattern="[0-9]*" maxLength={7} required defaultValue={String(phasing.get(row.budget_id)?.weights?.[index] ?? 1)} className="bg-background min-h-11 rounded-lg border px-3 tabular-nums" />
                          </label>
                        ))}
                      </div>
                    </ActionForm>
                  </div>
                </details>
              )}
            </CardContent>
          </Card>
        ))}
      </section>
      {monthly.rows.length > 0 && (
        <section className="mt-6" aria-labelledby="realise-mensuel">
          <h2 id="realise-mensuel" className="mb-3 text-lg font-semibold">{tr("Budget et réalisé mensuels", "Monthly budget and actuals")}</h2>
          <DataTable label={tr("Budget et réalisé mensuels des comptes budgétés", "Monthly budget and actuals of budgeted accounts")}>
            <thead>
              <tr>
                <th scope="col">{tr("Compte", "Account")}</th>
                {monthly.months.map(month => <th key={month} scope="col" className="text-right">{month}</th>)}
              </tr>
            </thead>
            <tbody>
              {monthly.rows.flatMap(row => [
                <tr key={`${row.account_id}-budget`} data-monthly-budget={numbers.get(row.account_id)}>
                  <th scope="row">{numbers.get(row.account_id) ?? "—"} · {tr("budget", "budget")}</th>
                  {row.months.map(cell => <td key={cell.month} className="text-muted-foreground text-right tabular-nums">{money(BigInt(cell.budget))}</td>)}
                </tr>,
                <tr key={`${row.account_id}-actual`}>
                  <th scope="row">{numbers.get(row.account_id) ?? "—"} · {tr("réalisé", "actual")}</th>
                  {row.months.map(cell => {
                    const over = BigInt(cell.actual) > BigInt(cell.budget);
                    return <td key={cell.month} className={`text-right tabular-nums ${over ? "font-semibold text-red-700 dark:text-red-300" : ""}`}>{cell.actual === "0" ? "—" : money(BigInt(cell.actual))}</td>;
                  })}
                </tr>,
              ])}
            </tbody>
          </DataTable>
        </section>
      )}
      <p className="text-muted-foreground mt-4 text-xs">{tr("Les brouillons sont exclus du réalisé. « Budget à date » : mois échus du profil saisonnier puis prorata du mois en cours ; sans profil, prorata linéaire des jours écoulés — un signal de pilotage, pas une règle comptable.", "Draft entries are excluded from actuals. \"Budget to date\": elapsed months of the seasonal profile, then pro rata of the current month; without a profile, linear over elapsed days — a management signal, not an accounting rule.")}</p>
    </>
  );
}
