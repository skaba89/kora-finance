import type { Metadata } from "next";
import Link from "next/link";

import { DataTable } from "@/components/data-table";
import { ActionForm } from "@/components/forms/action-form";
import { Field, SelectField } from "@/components/forms/field";
import { PageHeader } from "@/components/page-header";
import { EmployeeFields } from "@/components/payroll/employee-fields";
import { SimulationBanner } from "@/components/payroll/simulation-banner";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { createEmployeeAction, createRunAction } from "@/lib/actions/payroll";
import { api, read } from "@/lib/api/server";
import { formatDate } from "@/lib/format";
import { getDictionary } from "@/lib/i18n/server";
import { RUN_STATUSES, label, monthLabel, monthOptions } from "@/lib/payroll";
import { pageOffset, payrollPage } from "@/lib/payroll-access";

const PAGE = 50;

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getDictionary();
  return { title: t.nav.payroll };
}

export default async function PayrollPage({ params, searchParams }: PageProps<"/[lang]/dossiers/[companyId]/paie">) {
  const { companyId } = await params;
  const query = await searchParams;
  const { tr, english, locale, money, writable, base, t, currency } = await payrollPage(companyId);
  const offset = pageOffset(query.debut);
  const runsOffset = pageOffset(query.lots);
  const client = await api();
  const path = { company_id: companyId };
  const [employees, runs] = await Promise.all([
    read(client.GET("/api/v1/companies/{company_id}/payroll/employees", { params: { path, query: { limit: PAGE, offset } } })),
    read(client.GET("/api/v1/companies/{company_id}/payroll/runs", { params: { path, query: { limit: PAGE, offset: runsOffset } } })),
  ]);
  const today = new Date().toISOString().slice(0, 10);
  const href = (changes: { debut?: number; lots?: number }) =>
    `${base}?${new URLSearchParams({ debut: String(changes.debut ?? offset), lots: String(changes.lots ?? runsOffset) }).toString()}`;
  const pager = (total: number, start: number, key: "debut" | "lots", name: string) =>
    total > PAGE && (
      <nav className="mt-3 flex gap-3 text-sm" aria-label={name}>
        {start > 0 && <Link href={href({ [key]: Math.max(0, start - PAGE) })} className="text-primary underline-offset-4 hover:underline">{tr("Précédent", "Previous")}</Link>}
        {start + PAGE < total && <Link href={href({ [key]: start + PAGE })} className="text-primary underline-offset-4 hover:underline">{tr("Suivant", "Next")}</Link>}
      </nav>
    );

  return (
    <>
      <PageHeader title={t.nav.payroll} subtitle={tr("Registre des salariés, contrats datés et lots de paie mensuels simulés", "Staff register, dated contracts and simulated monthly payroll runs")} />
      <SimulationBanner english={english} />

      <section aria-labelledby="lots">
        <h2 id="lots" className="mb-3 text-lg font-semibold">{tr("Lots mensuels", "Monthly runs")}</h2>
        {writable && (
          <Card className="mb-4">
            <CardHeader><CardTitle>{tr("Préparer un mois", "Prepare a month")}</CardTitle></CardHeader>
            <CardContent>
              <ActionForm action={createRunAction.bind(null, companyId, english)} submitLabel={tr("Créer le lot", "Create run")} pendingLabel={t.common.pending}>
                <div className="grid gap-4 sm:grid-cols-2 lg:max-w-xl">
                  <SelectField name="month" label={tr("Mois", "Month")} options={monthOptions(locale)} defaultValue={String(Number(today.slice(5, 7)))} />
                  <Field name="year" label={tr("Année", "Year")} type="number" min={2026} max={2100} required defaultValue={today.slice(0, 4)} />
                </div>
                <p className="text-muted-foreground text-xs">{tr("Le lot reprend les contrats actifs du mois, en brouillon. Un seul lot non annulé par mois.", "The run uses the contracts active in the month, as a draft. Only one non-cancelled run per month.")}</p>
              </ActionForm>
            </CardContent>
          </Card>
        )}
        {runs.items.length === 0 ? (
          <p className="text-muted-foreground">{tr("Aucun lot de paie simulé.", "No simulated payroll run.")}</p>
        ) : (
          <>
            <ul className="space-y-3 sm:hidden">
              {runs.items.map(run => (
                <li key={run.id}>
                  <Link href={`${base}/lots/${run.id}`} className="hover:bg-muted/50 block rounded-xl border p-4">
                    <p className="flex items-center justify-between gap-2 font-medium">{monthLabel(run.period, locale)}<Badge variant={run.status === "FINALIZED" ? "default" : "secondary"}>{label(RUN_STATUSES, run.status, locale)}</Badge></p>
                    <p className="text-muted-foreground text-sm">{run.totals.slips} {tr("bulletin(s)", "payslip(s)")}</p>
                    <p className="mt-1 font-semibold tabular-nums">{tr("Net à payer", "Net payable")} : {money(run.totals.net_payable)}</p>
                  </Link>
                </li>
              ))}
            </ul>
            <DataTable label={tr("Lots de paie simulés", "Simulated payroll runs")} desktopOnly>
              <thead>
                <tr>
                  <th scope="col">{tr("Mois", "Month")}</th>
                  <th scope="col">{tr("Statut", "Status")}</th>
                  <th scope="col" className="text-right">{tr("Bulletins", "Payslips")}</th>
                  <th scope="col" className="text-right">{tr("Brut", "Gross")}</th>
                  <th scope="col" className="text-right">{tr("Net à payer", "Net payable")}</th>
                  <th scope="col" className="text-right">{tr("Coût employeur", "Employer cost")}</th>
                </tr>
              </thead>
              <tbody>
                {runs.items.map(run => (
                  <tr key={run.id}>
                    <td><Link href={`${base}/lots/${run.id}`} className="text-primary font-medium underline-offset-4 hover:underline">{monthLabel(run.period, locale)}</Link></td>
                    <td><Badge variant={run.status === "FINALIZED" ? "default" : "secondary"}>{label(RUN_STATUSES, run.status, locale)}</Badge></td>
                    <td className="text-right tabular-nums">{run.totals.slips}</td>
                    <td className="text-right tabular-nums">{money(run.totals.gross)}</td>
                    <td className="text-right tabular-nums">{money(run.totals.net_payable)}</td>
                    <td className="text-right tabular-nums">{money(run.totals.employer_cost)}</td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
            {pager(runs.total, runsOffset, "lots", tr("Pagination des lots", "Runs pagination"))}
          </>
        )}
      </section>

      <section className="mt-8" aria-labelledby="registre">
        <h2 id="registre" className="mb-3 text-lg font-semibold">{tr("Registre des salariés", "Staff register")} ({employees.total})</h2>
        {employees.items.length === 0 ? (
          <p role="status" className="text-muted-foreground">{tr("Aucun salarié inscrit.", "No employee recorded.")}</p>
        ) : (
          <>
            <ul className="space-y-3 sm:hidden">
              {employees.items.map(employee => (
                <li key={employee.id}>
                  <Link href={`${base}/salaries/${employee.id}`} className="hover:bg-muted/50 block rounded-xl border p-4">
                    <p className="font-medium wrap-anywhere">{employee.matricule} — {employee.full_name}</p>
                    <p className="text-muted-foreground text-sm">{employee.job_title ?? tr("Fonction non renseignée", "No job title")}</p>
                    <p className="mt-1 font-semibold tabular-nums">{employee.latest_contract ? money(employee.latest_contract.base_salary) : tr("Aucun contrat", "No contract")}</p>
                  </Link>
                </li>
              ))}
            </ul>
            <DataTable label={tr("Registre des salariés", "Staff register")} desktopOnly>
              <thead>
                <tr>
                  <th scope="col">{tr("Matricule", "Staff number")}</th>
                  <th scope="col">{tr("Nom", "Name")}</th>
                  <th scope="col">{tr("Fonction", "Job title")}</th>
                  <th scope="col">{tr("Département", "Department")}</th>
                  <th scope="col">{tr("Entrée", "Joined")}</th>
                  <th scope="col">{tr("Sortie", "Left")}</th>
                  <th scope="col" className="text-right">{tr("Dernier salaire de base", "Latest base salary")}</th>
                </tr>
              </thead>
              <tbody>
                {employees.items.map(employee => (
                  <tr key={employee.id}>
                    <td><Link href={`${base}/salaries/${employee.id}`} className="text-primary font-medium underline-offset-4 hover:underline">{employee.matricule}</Link></td>
                    <td>{employee.full_name}</td>
                    <td>{employee.job_title ?? "—"}</td>
                    <td>{employee.department ?? "—"}</td>
                    <td>{formatDate(employee.hired_on, locale)}</td>
                    <td>{employee.left_on ? formatDate(employee.left_on, locale) : "—"}</td>
                    <td className="text-right tabular-nums">{employee.latest_contract ? money(employee.latest_contract.base_salary) : tr("Aucun contrat", "No contract")}</td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
            {pager(employees.total, offset, "debut", tr("Pagination du registre", "Register pagination"))}
          </>
        )}
        {writable && (
          <Card className="mt-4">
            <CardHeader><CardTitle>{tr("Inscrire un salarié", "Add an employee")}</CardTitle></CardHeader>
            <CardContent>
              <ActionForm action={createEmployeeAction.bind(null, companyId, english)} submitLabel={tr("Inscrire", "Add")} pendingLabel={t.common.pending}>
                <EmployeeFields english={english} />
                <p className="text-muted-foreground text-xs">{tr("Le salaire se saisit ensuite, dans un contrat daté.", "The salary is entered next, in a dated contract.")} ({currency})</p>
              </ActionForm>
            </CardContent>
          </Card>
        )}
      </section>
    </>
  );
}
