"use server";

import { refresh } from "next/cache";

import { api } from "@/lib/api/server";

import type { ActionState } from "./state";
import { failure, field } from "./support";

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
