import Link from "next/link";

import { ActionForm } from "@/components/forms/action-form";
import { Field, SelectField } from "@/components/forms/field";
import { PageHeader } from "@/components/page-header";
import { EmployeeFields } from "@/components/payroll/employee-fields";
import { SimulationBanner } from "@/components/payroll/simulation-banner";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { createContractAction, endContractAction, updateEmployeeAction } from "@/lib/actions/payroll";
import { api, read } from "@/lib/api/server";
import { formatDate } from "@/lib/format";
import { CONTRACT_KINDS, label, options } from "@/lib/payroll";
import { payrollPage } from "@/lib/payroll-access";

export default async function EmployeePage({ params }: PageProps<"/[lang]/dossiers/[companyId]/paie/salaries/[employeeId]">) {
  const { companyId, employeeId } = await params;
  const { tr, english, locale, money, writable, base, t, currency } = await payrollPage(companyId, employeeId);
  const employee = await read((await api()).GET("/api/v1/companies/{company_id}/payroll/employees/{employee_id}", {
    params: { path: { company_id: companyId, employee_id: employeeId } },
  }));
  const contracts = [...employee.contracts].reverse();
  const identity = [
    [tr("Fonction", "Job title"), employee.job_title],
    [tr("Département", "Department"), employee.department],
    [tr("Catégorie professionnelle", "Professional category"), employee.category],
    [tr("Numéro CNSS", "CNSS number"), employee.cnss_number],
    [tr("Date d'entrée", "Start date"), formatDate(employee.hired_on, locale)],
    [tr("Date de sortie", "Leaving date"), employee.left_on ? formatDate(employee.left_on, locale) : null],
  ] as const;
  return (
    <>
      <p className="mb-2 text-sm"><Link href={base} className="text-primary underline-offset-4 hover:underline">← {tr("Paie", "Payroll")}</Link></p>
      <PageHeader title={`${employee.matricule} — ${employee.full_name}`} subtitle={tr("Fiche salarié et contrats", "Employee record and contracts")} />
      <SimulationBanner english={english} />
      <dl className="mb-6 grid gap-3 sm:grid-cols-3">
        {identity.map(([name, value]) => (
          <div key={name} className="rounded-xl border p-3">
            <dt className="text-muted-foreground text-sm">{name}</dt>
            <dd className="font-semibold wrap-anywhere">{value ?? tr("Non renseigné", "Not provided")}</dd>
          </div>
        ))}
      </dl>

      <section aria-labelledby="contrats">
        <h2 id="contrats" className="mb-3 text-lg font-semibold">{tr("Contrats et avenants", "Contracts and amendments")}</h2>
        {contracts.length === 0 ? (
          <p role="status" className="text-muted-foreground">{tr("Aucun contrat : ce salarié n'entre dans aucun lot de paie.", "No contract: this employee is not included in any payroll run.")}</p>
        ) : (
          <ul className="space-y-3">
            {contracts.map(contract => (
              <li key={contract.id} className="rounded-xl border p-4">
                <p className="font-medium">{label(CONTRACT_KINDS, contract.kind, locale)} — <span className="tabular-nums">{money(contract.base_salary)}</span> {tr("par mois", "per month")}</p>
                <p className="text-muted-foreground text-sm">
                  {contract.ends_on
                    ? tr(`Du ${formatDate(contract.starts_on, locale)} au ${formatDate(contract.ends_on, locale)}`, `From ${formatDate(contract.starts_on, locale)} to ${formatDate(contract.ends_on, locale)}`)
                    : tr(`Depuis le ${formatDate(contract.starts_on, locale)}, sans date de fin`, `Since ${formatDate(contract.starts_on, locale)}, no end date`)}
                </p>
                {writable && (
                  <details className="mt-2">
                    <summary className="text-primary min-h-11 cursor-pointer py-2 text-sm">{tr("Fixer la date de fin", "Set the end date")}</summary>
                    <ActionForm action={endContractAction.bind(null, companyId, employeeId, contract.id, english)} submitLabel={tr("Enregistrer la date de fin", "Save end date")} pendingLabel={t.common.pending} variant="outline">
                      <div className="sm:max-w-xs">
                        <Field id={`fin-${contract.id}`} name="ends_on" label={tr("Date de fin", "End date")} type="date" required min={contract.starts_on} defaultValue={contract.ends_on ?? ""} />
                      </div>
                    </ActionForm>
                  </details>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>

      {writable && (
        <div className="mt-6 grid gap-4">
          <Card>
            <CardHeader><CardTitle>{contracts.length === 0 ? tr("Premier contrat", "First contract") : tr("Nouveau contrat ou avenant", "New contract or amendment")}</CardTitle></CardHeader>
            <CardContent>
              <ActionForm action={createContractAction.bind(null, companyId, employeeId, english)} submitLabel={tr("Enregistrer le contrat", "Save contract")} pendingLabel={t.common.pending} resetOnSuccess>
                <div className="grid gap-4 sm:grid-cols-2">
                  <SelectField name="kind" label={tr("Type de contrat", "Contract type")} options={options(CONTRACT_KINDS, locale)} />
                  <Field name="base_salary" label={`${tr("Salaire de base mensuel", "Monthly base salary")} (${currency})`} inputMode="numeric" required autoComplete="off" />
                  <Field name="starts_on" label={tr("Date d'effet", "Effective date")} type="date" required min={employee.hired_on} defaultValue={contracts.length === 0 ? employee.hired_on : undefined} />
                  <Field id="champ-contrat-fin" name="ends_on" label={tr("Fin du contrat (facultative)", "Contract end (optional)")} type="date" />
                </div>
                {contracts.length > 0 && (
                  <label className="flex min-h-11 items-center gap-2 text-sm">
                    <input type="checkbox" name="amends_current" value="1" defaultChecked className="size-4" />
                    {tr("Avenant : clôturer le contrat en cours la veille de la date d'effet", "Amendment: end the current contract the day before the effective date")}
                  </label>
                )}
                <p className="text-muted-foreground text-xs">{tr("Un salaire enregistré n'est jamais écrasé : l'historique est conservé.", "A recorded salary is never overwritten: the history is kept.")}</p>
              </ActionForm>
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>{tr("Modifier la fiche", "Edit the record")}</CardTitle></CardHeader>
            <CardContent>
              <ActionForm action={updateEmployeeAction.bind(null, companyId, employeeId, english)} submitLabel={tr("Mettre à jour la fiche", "Update record")} pendingLabel={t.common.pending} variant="outline">
                <EmployeeFields english={english} employee={employee} />
              </ActionForm>
            </CardContent>
          </Card>
        </div>
      )}
    </>
  );
}
