"use client";

import { ActionForm } from "@/components/forms/action-form";
import { Field } from "@/components/forms/field";
import type { ActionState } from "@/lib/actions/state";

/** Bornes identiques à l'API (`LicenseActivationIn.reason`, motifs partagés avec la suspension). */
import { REASON_MAX_LENGTH, REASON_MIN_LENGTH } from "./license-suspension-form";

export type LicenseActivationLabels = {
  activate: string;
  reason: string;
  reasonHint: string;
  confirm: string;
  pending: string;
};

/**
 * Activation d'une période d'essai (conversion essai → payé, M6c10) : motif
 * obligatoire et confirmation explicite — la conversion est définitive (aucun
 * retour à l'essai) et aucun paiement n'est enregistré. Côté API, un double
 * envoi répond `changed:false` sans second événement d'audit ; une période
 * suspendue est refusée (422) jusqu'à réactivation.
 */
export function LicenseActivationForm({
  action,
  labels,
  fieldId,
}: {
  action: (state: ActionState, formData: FormData) => Promise<ActionState>;
  labels: LicenseActivationLabels;
  fieldId: string;
}) {
  return (
    <ActionForm
      action={action}
      submitLabel={labels.activate}
      pendingLabel={labels.pending}
      variant="outline"
      confirm={labels.confirm}
      resetOnSuccess
      className="gap-2"
    >
      <Field
        id={`motif-activation-${fieldId}`}
        name="reason"
        label={labels.reason}
        hint={labels.reasonHint}
        required
        minLength={REASON_MIN_LENGTH}
        maxLength={REASON_MAX_LENGTH}
        autoComplete="off"
      />
    </ActionForm>
  );
}
