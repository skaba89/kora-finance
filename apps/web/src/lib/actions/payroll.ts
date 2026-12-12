"use server";

import { refresh } from "next/cache";
import { redirect } from "next/navigation";

import { failure, field, optionalField } from "@/lib/actions/support";
import { parseAmount } from "@/lib/amounts";
import { api } from "@/lib/api/server";
import { CONTRACT_KINDS, ITEM_KINDS, type ContractKind, type ItemKind } from "@/lib/payroll";
import type { ActionState } from "./state";

/* Paie en simulation (P17) : l'API décide et calcule ; aucune écriture comptable n'est créée. */

const DATE = /^\d{4}-\d{2}-\d{2}$/;

const invalid = (english: boolean, fr: string, en: string): ActionState => ({ status: "error", message: english ? en : fr });
const done = (english: boolean, fr: string, en: string): ActionState => ({ status: "success", message: english ? en : fr });

function employeeBody(formData: FormData) {
  const left = field(formData, "left_on");
  return {
    matricule: field(formData, "matricule"),
    full_name: field(formData, "full_name"),
    job_title: optionalField(formData, "job_title"),
    department: optionalField(formData, "department"),
    category: optionalField(formData, "category"),
    cnss_number: optionalField(formData, "cnss_number"),
    hired_on: field(formData, "hired_on"),
    left_on: left === "" ? null : left,
  };
}

function validEmployee(body: ReturnType<typeof employeeBody>): boolean {
  return Boolean(body.matricule && body.full_name) && DATE.test(body.hired_on) && (body.left_on === null || DATE.test(body.left_on));
}

export async function createEmployeeAction(companyId: string, english: boolean, _: ActionState, formData: FormData): Promise<ActionState> {
  const body = employeeBody(formData);
  if (!validEmployee(body)) return invalid(english, "Renseignez le matricule, le nom et la date d'entrée.", "Fill in the staff number, the name and the start date.");
  const { data, error, response } = await (await api()).POST("/api/v1/companies/{company_id}/payroll/employees", {
    params: { path: { company_id: companyId } },
    body,
  });
  if (!response.ok || !data) return failure(error);
  redirect(`/dossiers/${companyId}/paie/salaries/${data.id}`);
}

export async function updateEmployeeAction(companyId: string, employeeId: string, english: boolean, _: ActionState, formData: FormData): Promise<ActionState> {
  const body = employeeBody(formData);
  if (!validEmployee(body)) return invalid(english, "Renseignez le nom et des dates valides.", "Fill in the name and valid dates.");
  const { error, response } = await (await api()).PUT("/api/v1/companies/{company_id}/payroll/employees/{employee_id}", {
    params: { path: { company_id: companyId, employee_id: employeeId } },
    body,
  });
  if (!response.ok) return failure(error);
  refresh();
  return done(english, "Fiche mise à jour.", "Record updated.");
}

/** Nouveau contrat, ou avenant qui clôt la veille le contrat en cours : aucun salaire n'est écrasé. */
export async function createContractAction(companyId: string, employeeId: string, english: boolean, _: ActionState, formData: FormData): Promise<ActionState> {
  const kind = field(formData, "kind");
  const salary = parseAmount(field(formData, "base_salary"), 0);
  const startsOn = field(formData, "starts_on");
  const endsOn = optionalField(formData, "ends_on");
  if (!Object.hasOwn(CONTRACT_KINDS, kind) || !salary || salary === "0" || !DATE.test(startsOn) || (endsOn !== null && !DATE.test(endsOn))) {
    return invalid(english, "Renseignez le type, un salaire de base positif et des dates valides.", "Fill in the type, a positive base salary and valid dates.");
  }
  const { error, response } = await (await api()).POST("/api/v1/companies/{company_id}/payroll/employees/{employee_id}/contracts", {
    params: { path: { company_id: companyId, employee_id: employeeId } },
    body: { kind: kind as ContractKind, base_salary: salary, starts_on: startsOn, ends_on: endsOn, amends_current: formData.get("amends_current") === "1" },
  });
  if (!response.ok) return failure(error);
  refresh();
  return done(english, "Contrat enregistré.", "Contract recorded.");
}

export async function endContractAction(companyId: string, employeeId: string, contractId: string, english: boolean, _: ActionState, formData: FormData): Promise<ActionState> {
  const endsOn = field(formData, "ends_on");
  if (!DATE.test(endsOn)) return invalid(english, "Indiquez une date de fin.", "Enter an end date.");
  const { error, response } = await (await api()).PUT("/api/v1/companies/{company_id}/payroll/employees/{employee_id}/contracts/{contract_id}/end", {
    params: { path: { company_id: companyId, employee_id: employeeId, contract_id: contractId } },
    body: { ends_on: endsOn },
  });
  if (!response.ok) return failure(error);
  refresh();
  return done(english, "Date de fin enregistrée.", "End date recorded.");
}

export async function createRunAction(companyId: string, english: boolean, _: ActionState, formData: FormData): Promise<ActionState> {
  const year = Number(field(formData, "year"));
  const month = Number(field(formData, "month"));
  if (!Number.isInteger(year) || year < 2000 || year > 2100 || !Number.isInteger(month) || month < 1 || month > 12) {
    return invalid(english, "Choisissez un mois et une année valides.", "Choose a valid month and year.");
  }
  const { data, error, response } = await (await api()).POST("/api/v1/companies/{company_id}/payroll/runs", {
    params: { path: { company_id: companyId } },
    body: { year, month },
  });
  if (!response.ok || !data) return failure(error);
  redirect(`/dossiers/${companyId}/paie/lots/${data.id}`);
}

export async function recalculateRunAction(companyId: string, runId: string, english: boolean): Promise<ActionState> {
  const { error, response } = await (await api()).POST("/api/v1/companies/{company_id}/payroll/runs/{run_id}/recalculate", {
    params: { path: { company_id: companyId, run_id: runId } },
  });
  if (!response.ok) return failure(error);
  refresh();
  return done(english, "Lot recalculé.", "Payroll run recalculated.");
}

/** `expectedRevision` : révision affichée ; l'API refuse (409) si le lot a changé entre-temps. */
export async function finalizeRunAction(companyId: string, runId: string, expectedRevision: number, english: boolean): Promise<ActionState> {
  const { error, response } = await (await api()).POST("/api/v1/companies/{company_id}/payroll/runs/{run_id}/finalize", {
    params: { path: { company_id: companyId, run_id: runId } },
    body: { expected_revision: expectedRevision },
  });
  if (!response.ok) return failure(error);
  refresh();
  return done(english, "Lot arrêté : il n'est plus modifiable.", "Payroll run finalised: it can no longer be changed.");
}

export async function cancelRunAction(companyId: string, runId: string, expectedRevision: number, english: boolean, _: ActionState, formData: FormData): Promise<ActionState> {
  const reason = field(formData, "reason");
  if (reason.length < 3 || reason.length > 500) return invalid(english, "Indiquez un motif (3 à 500 caractères).", "Give a reason (3 to 500 characters).");
  const { error, response } = await (await api()).POST("/api/v1/companies/{company_id}/payroll/runs/{run_id}/cancel", {
    params: { path: { company_id: companyId, run_id: runId } },
    body: { expected_revision: expectedRevision, reason },
  });
  if (!response.ok) return failure(error);
  refresh();
  return done(english, "Lot annulé.", "Payroll run cancelled.");
}

export async function addItemAction(companyId: string, slipId: string, english: boolean, _: ActionState, formData: FormData): Promise<ActionState> {
  const kind = field(formData, "kind");
  const amount = parseAmount(field(formData, "amount"), 0);
  if (!Object.hasOwn(ITEM_KINDS, kind) || !amount || amount === "0") {
    return invalid(english, "Choisissez une nature et un montant positif.", "Choose a type and a positive amount.");
  }
  const { error, response } = await (await api()).POST("/api/v1/companies/{company_id}/payroll/payslips/{slip_id}/items", {
    params: { path: { company_id: companyId, slip_id: slipId } },
    body: { kind: kind as ItemKind, label: field(formData, "label"), amount },
  });
  if (!response.ok) return failure(error);
  refresh();
  return done(english, "Élément ajouté, bulletin recalculé.", "Item added, payslip recalculated.");
}

export async function removeItemAction(companyId: string, slipId: string, itemId: string, english: boolean): Promise<ActionState> {
  const { error, response } = await (await api()).DELETE("/api/v1/companies/{company_id}/payroll/payslips/{slip_id}/items/{item_id}", {
    params: { path: { company_id: companyId, slip_id: slipId, item_id: itemId } },
  });
  if (!response.ok) return failure(error);
  refresh();
  return done(english, "Élément retiré, bulletin recalculé.", "Item removed, payslip recalculated.");
}
