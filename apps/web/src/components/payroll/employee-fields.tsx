import { Field } from "@/components/forms/field";
import type { components } from "@/lib/api/schema";

type Employee = components["schemas"]["PayrollEmployeeDetail"];

/** Champs d'identité d'un salarié ; le matricule n'est plus modifiable après création. */
export function EmployeeFields({ english, employee }: { english: boolean; employee?: Employee }) {
  const tr = (fr: string, en: string) => (english ? en : fr);
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      <Field name="matricule" label={tr("Matricule", "Staff number")} required maxLength={32} defaultValue={employee?.matricule} readOnly={Boolean(employee)} autoComplete="off" hint={employee ? tr("Non modifiable", "Cannot be changed") : undefined} />
      <Field name="full_name" label={tr("Nom complet", "Full name")} required maxLength={200} defaultValue={employee?.full_name} autoComplete="off" />
      <Field name="job_title" label={tr("Fonction", "Job title")} maxLength={120} defaultValue={employee?.job_title ?? ""} />
      <Field name="department" label={tr("Département", "Department")} maxLength={120} defaultValue={employee?.department ?? ""} />
      <Field name="category" label={tr("Catégorie professionnelle", "Professional category")} maxLength={120} defaultValue={employee?.category ?? ""} />
      <Field name="cnss_number" label={tr("Numéro CNSS (facultatif)", "CNSS number (optional)")} maxLength={40} defaultValue={employee?.cnss_number ?? ""} autoComplete="off" />
      <Field name="hired_on" label={tr("Date d'entrée", "Start date")} type="date" required defaultValue={employee?.hired_on} />
      <Field name="left_on" label={tr("Date de sortie (facultative)", "Leaving date (optional)")} type="date" defaultValue={employee?.left_on ?? ""} />
    </div>
  );
}
