"use client";

import { ActionForm } from "@/components/forms/action-form";
import { Field, SelectField } from "@/components/forms/field";
import { REASON_MAX_LENGTH, REASON_MIN_LENGTH } from "@/components/licenses/license-suspension-form";
import type { ActionState } from "@/lib/actions/state";
import { nextDay } from "@/lib/licenses";

export type LicenseCreateLabels = {
  submit: string;
  offer: string;
  noOffer: string;
  kind: string;
  kinds: { paid: string; trial: string };
  startsOn: string;
  endsOn: string;
  endsOnHint: string;
  reason: string;
  reasonHint: string;
  confirm: string;
  pending: string;
};

/**
 * Première attribution d'une période (C03) : offre publiée, type, dates et motif,
 * confirmation explicite. Début au plus tôt aujourd'hui (UTC), sans rétroactivité.
 */
export function LicenseCreateForm({
  action,
  offers,
  today,
  labels,
}: {
  action: (state: ActionState, formData: FormData) => Promise<ActionState>;
  offers: readonly { value: string; label: string }[];
  today: string;
  labels: LicenseCreateLabels;
}) {
  if (offers.length === 0) return <p className="text-muted-foreground text-sm">{labels.noOffer}</p>;
  return (
    <ActionForm
      action={action}
      submitLabel={labels.submit}
      pendingLabel={labels.pending}
      variant="outline"
      confirm={labels.confirm}
      resetOnSuccess
      className="gap-3"
    >
      <SelectField id="attribution-offre" name="offer" label={labels.offer} options={[...offers]} required />
      <SelectField
        id="attribution-type"
        name="kind"
        label={labels.kind}
        defaultValue="trial"
        options={[
          { value: "trial", label: labels.kinds.trial },
          { value: "paid", label: labels.kinds.paid },
        ]}
      />
      <div className="grid gap-3 sm:grid-cols-2">
        <Field
          id="attribution-debut"
          name="starts_on"
          type="date"
          label={labels.startsOn}
          required
          min={today}
          defaultValue={today}
        />
        <Field
          id="attribution-fin"
          name="ends_on"
          type="date"
          label={labels.endsOn}
          hint={labels.endsOnHint}
          required
          min={nextDay(today)}
        />
      </div>
      <Field
        id="attribution-motif"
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
