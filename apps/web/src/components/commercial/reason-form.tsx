"use client";

import type { ReactNode } from "react";

import { ActionForm } from "@/components/forms/action-form";
import { Field } from "@/components/forms/field";
import type { ActionState } from "@/lib/actions/state";

export type ReasonFormLabels = {
  submit: string;
  confirm?: string;
  reason: string;
  reasonHint: string;
  pending: string;
};

/** Action tracée : motif obligatoire (bornes de l'API) et confirmation explicite. */
export function ReasonForm({
  action,
  labels,
  fieldId,
  variant = "default",
  children,
}: {
  action: (state: ActionState, formData: FormData) => Promise<ActionState>;
  labels: ReasonFormLabels;
  fieldId: string;
  variant?: "default" | "outline" | "destructive";
  children?: ReactNode;
}) {
  return (
    <ActionForm
      action={action}
      submitLabel={labels.submit}
      pendingLabel={labels.pending}
      variant={variant}
      confirm={labels.confirm}
      resetOnSuccess
      className="gap-3"
    >
      {children}
      <Field
        id={`motif-${fieldId}`}
        name="reason"
        label={labels.reason}
        hint={labels.reasonHint}
        required
        minLength={3}
        maxLength={500}
        autoComplete="off"
      />
    </ActionForm>
  );
}
