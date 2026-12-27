"use client";

import { ActionForm } from "@/components/forms/action-form";
import { Field } from "@/components/forms/field";
import type { ActionState } from "@/lib/actions/state";
import type { Module } from "@/lib/module-names";

export type OfferPublishLabels = {
  submit: string;
  code: string;
  codeHint: string;
  version: string;
  modules: string;
  modulesHint: string;
  activeDossiers: string;
  collaborators: string;
  limitHint: string;
  confirm: string;
  pending: string;
};

/**
 * Publication d'une version d'offre (C03) : code, version, modules et plafonds.
 * Aucun prix : la grille tarifaire n'est pas validée. La version publiée est
 * immuable ; une correction se publie en version suivante.
 */
export function OfferPublishForm({
  action,
  modules,
  labels,
}: {
  action: (state: ActionState, formData: FormData) => Promise<ActionState>;
  modules: readonly { value: Module; label: string }[];
  labels: OfferPublishLabels;
}) {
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
      <div className="grid gap-3 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <Field
          id="offre-code"
          name="code"
          label={labels.code}
          hint={labels.codeHint}
          required
          maxLength={64}
          pattern="[a-z0-9][a-z0-9\-]*"
          autoComplete="off"
        />
        <Field
          id="offre-version"
          name="version"
          type="number"
          label={labels.version}
          required
          min={1}
          step={1}
          defaultValue={1}
        />
      </div>
      <fieldset className="space-y-2" aria-describedby="offre-modules-aide">
        <legend className="text-sm font-medium">{labels.modules}</legend>
        <p id="offre-modules-aide" className="text-muted-foreground text-xs">{labels.modulesHint}</p>
        <div className="grid gap-2 sm:grid-cols-2">
          {modules.map((module) => (
            <label key={module.value} className="flex min-h-11 items-center gap-2 text-sm">
              <input type="checkbox" name="modules" value={module.value} className="size-4" />
              {module.label}
            </label>
          ))}
        </div>
      </fieldset>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field
          id="offre-dossiers"
          name="active_dossiers"
          type="number"
          label={labels.activeDossiers}
          hint={labels.limitHint}
          min={0}
          step={1}
        />
        <Field
          id="offre-collaborateurs"
          name="collaborators"
          type="number"
          label={labels.collaborators}
          hint={labels.limitHint}
          min={0}
          step={1}
        />
      </div>
    </ActionForm>
  );
}
