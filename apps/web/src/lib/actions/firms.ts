"use server";

import { refresh } from "next/cache";
import { redirect } from "next/navigation";

import { api } from "@/lib/api/server";

import type { ActionState } from "./state";
import { failure, field } from "./support";

/** Création d'un cabinet : le créateur en devient administrateur (contrôle backend). */
export async function createFirmAction(_: ActionState, formData: FormData): Promise<ActionState> {
  const name = field(formData, "name");
  if (!name) return { status: "error", message: "Renseignez le nom du cabinet." };
  const { data, error } = await (await api()).POST("/api/v1/firms", { body: { name } });
  if (!data) return failure(error);
  redirect(`/cabinets/${data.id}`);
}

/** Le backend recontrôle l'appartenance et le rôle administrateur à chaque requête. */
export async function assignFirmCollaboratorAction(
  firmId: string,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const firmMembershipId = field(formData, "firm_membership_id");
  const companyId = field(formData, "company_id");
  if (!firmMembershipId || !companyId) {
    return { status: "error", message: "Sélectionnez un collaborateur et un dossier." };
  }
  const { error, response } = await (await api()).POST("/api/v1/firms/{firm_id}/assignments", {
    params: { path: { firm_id: firmId } },
    body: { firm_membership_id: firmMembershipId, company_id: companyId },
  });
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: "Collaborateur affecté au dossier." };
}


/** Révoque une seule affectation, sans retirer le membre du cabinet. */
export async function revokeFirmAssignmentAction(
  firmId: string,
  assignmentId: string,
  _: ActionState,
): Promise<ActionState> {
  const { error, response } = await (await api()).DELETE(
    "/api/v1/firms/{firm_id}/assignments/{assignment_id}",
    { params: { path: { firm_id: firmId, assignment_id: assignmentId } } },
  );
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: "Accès au dossier retiré pour ce collaborateur." };
}

/** Ajout d'un collaborateur existant, validé par l'administrateur du cabinet. */
export async function addFirmMemberAction(
  firmId: string,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const email = field(formData, "email").trim();
  if (!email) return { status: "error", message: "Renseignez l'adresse email du collaborateur." };
  const { error, response } = await (await api()).POST("/api/v1/firms/{firm_id}/members", {
    params: { path: { firm_id: firmId } },
    body: { email, role: "CABINET_COLLABORATEUR" },
  });
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: "Collaborateur ajouté au cabinet." };
}

/** Suppression de l'adhésion : supprime aussi toutes les affectations du collaborateur. */
export async function revokeFirmMemberAction(
  firmId: string,
  membershipId: string,
  _: ActionState,
): Promise<ActionState> {
  const { error, response } = await (await api()).DELETE(
    "/api/v1/firms/{firm_id}/members/{membership_id}",
    { params: { path: { firm_id: firmId, membership_id: membershipId } } },
  );
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: "Collaborateur retiré du cabinet et des dossiers associés." };
}
