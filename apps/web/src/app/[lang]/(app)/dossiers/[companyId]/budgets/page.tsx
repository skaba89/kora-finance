import { notFound } from "next/navigation";
import { api, read } from "@/lib/api/server";
import { can, getCompany, getFiscalYears } from "@/lib/dal";
import { getDictionary } from "@/lib/i18n/server";
import { formatMoney } from "@/lib/format";
import { pickFiscalYear } from "@/lib/periods";
import { PageHeader } from "@/components/page-header";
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
  const rows = await read((await api()).GET("/api/v1/companies/{company_id}/budget-actuals", {
    params: { path: { company_id: companyId }, query: { fiscal_year_id: year.id } },
  }));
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
        <button className="bg-primary text-primary-foreground min-h-11 rounded-lg px-4" type="submit">{tr("Afficher", "Show")}</button>
      </form>
      <section className="grid gap-3 sm:grid-cols-3" aria-label={title}>
        {([[tr("Budget", "Budget"), budget], [tr("Réalisé", "Actual"), actual], [tr("Disponible", "Remaining"), budget - actual]] as [string, bigint][]).map(([label, amount]) => (
          <Card key={String(label)}>
            <CardHeader><CardTitle className="text-sm">{String(label)}</CardTitle></CardHeader>
            <CardContent className="wrap-anywhere text-xl font-semibold tabular-nums">{money(BigInt(amount))}</CardContent>
          </Card>
        ))}
      </section>
      <section className="mt-4 space-y-3">
        {rows.length === 0 && <p role="status">{tr("Aucun budget enregistré pour cet exercice.", "No budgets recorded for this fiscal year.")}</p>}
        {rows.map(row => (
          <Card key={row.account_id}>
            <CardHeader><CardTitle className="text-base">{tr("Compte", "Account")} {row.number} {row.exceeded && <span className="text-destructive text-sm">— {tr("Dépassement", "Over budget")}</span>}</CardTitle></CardHeader>
            <CardContent>
              <dl className="grid gap-2 sm:grid-cols-3">
                {([[tr("Budget", "Budget"), row.budget], [tr("Réalisé", "Actual"), row.actual], [tr("Disponible", "Remaining"), row.remaining]] as [string, string][]).map(([label, amount]) => (
                  <div key={label}><dt className="text-muted-foreground text-sm">{label}</dt><dd className="wrap-anywhere font-medium tabular-nums">{money(BigInt(amount))}</dd></div>
                ))}
              </dl>
            </CardContent>
          </Card>
        ))}
      </section>
      <p className="text-muted-foreground mt-4 text-xs">{tr("Consultation uniquement. Les brouillons sont exclus.", "Read only. Draft entries are excluded.")}</p>
    </>
  );
}
