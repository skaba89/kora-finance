import type { ReactNode } from "react";

import { ActionForm } from "@/components/forms/action-form";
import { Field } from "@/components/forms/field";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { ActionState } from "@/lib/actions/state";

import { type AxisTemplate, type AxisValue, WeightFields } from "./axis-allocation-form";

type FormAction = (state: ActionState, formData: FormData) => Promise<ActionState>;

function Panel({ title, children }: { title: string; children: ReactNode }) {
  return <Card><CardHeader><CardTitle>{title}</CardTitle></CardHeader><CardContent>{children}</CardContent></Card>;
}

function IdentityForm({ action, prefix, submitLabel, placeholder, english }: { action: FormAction; prefix: string; submitLabel: string; placeholder: string; english: boolean }) {
  return (
    <ActionForm action={action} submitLabel={submitLabel} pendingLabel={english ? "Saving…" : "Enregistrement…"} resetOnSuccess>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field id={`${prefix}-code`} name="code" label="Code" required maxLength={64} placeholder={placeholder} />
        <Field id={`${prefix}-libelle`} name="label" label={english ? "Name" : "Libellé"} required maxLength={200} />
      </div>
    </ActionForm>
  );
}

/** Catalogue des axes ; le formulaire n'apparaît que si `createAction` est fournie. */
export function AxisCatalogue({ axes, createAction, english }: { axes: (AxisValue & { is_active: boolean })[]; createAction?: FormAction; english: boolean }) {
  const tr = (fr: string, en: string) => (english ? en : fr);
  return (
    <section className="mt-6 grid gap-4 lg:grid-cols-2" aria-label={tr("Axes analytiques", "Analytic axes")}>
      <Panel title={tr("Axes analytiques", "Analytic axes")}>
        <p className="text-muted-foreground mb-3 text-sm">{tr("Chaque axe (site, projet…) répartit les mêmes montants : les axes se lisent séparément et ne s'additionnent jamais.", "Each axis (site, project…) splits the same amounts: axes are read separately and never added together.")}</p>
        {axes.length === 0 ? (
          <p role="status" className="text-muted-foreground">{tr("Aucun axe. Créez par exemple SITE ou PROJET.", "No axis yet. Create SITE or PROJECT, for example.")}</p>
        ) : (
          <ul className="divide-y">
            {axes.map(axis => (
              <li key={axis.id} className="flex flex-wrap items-center gap-3 py-2">
                <span className="font-mono text-sm">{axis.code}</span><span>{axis.label}</span>
                {!axis.is_active && <span className="text-muted-foreground text-xs">{tr("inactif", "inactive")}</span>}
              </li>
            ))}
          </ul>
        )}
      </Panel>
      {createAction && (
        <Panel title={tr("Créer un axe", "Create an analytic axis")}>
          <IdentityForm action={createAction} prefix="axe" submitLabel={tr("Créer l'axe", "Create axis")} placeholder="SITE" english={english} />
        </Panel>
      )}
    </section>
  );
}

/** Valeurs et modèles de l'axe choisi ; sans actions, affichage seul (lecteur). */
export function AxisSetup({ axis, values, valuesTotal, templates, actions, english }: {
  axis: { code: string; label: string };
  values: AxisValue[];
  valuesTotal: number;
  templates: AxisTemplate[];
  actions?: { createValue: FormAction; createTemplate: FormAction };
  english: boolean;
}) {
  const tr = (fr: string, en: string) => (english ? en : fr);
  const codes = new Map(values.map(value => [value.id, value.code]));
  return (
    <section className="mt-6 grid gap-4 lg:grid-cols-2" aria-label={tr(`Valeurs et modèles de l'axe ${axis.code}`, `Values and templates of axis ${axis.code}`)}>
      <Panel title={tr(`Valeurs de l'axe ${axis.code}`, `${axis.code} values`)}>
        {values.length === 0 ? (
          <p role="status" className="text-muted-foreground">{tr("Aucune valeur : créez-en une pour pouvoir ventiler sur cet axe.", "No value yet: create one to allocate on this axis.")}</p>
        ) : (
          <ul className="divide-y">{values.map(value => <li key={value.id} className="flex gap-3 py-2"><span className="font-mono text-sm">{value.code}</span><span>{value.label}</span></li>)}</ul>
        )}
        {valuesTotal > values.length && <p className="text-muted-foreground mt-2 text-sm">{tr(`${values.length} premières valeurs sur ${valuesTotal} proposées à la saisie ; le rapport les comprend toutes.`, `First ${values.length} of ${valuesTotal} values available for entry; the report includes all of them.`)}</p>}
        {actions && (
          <div className="mt-4 border-t pt-4">
            <IdentityForm action={actions.createValue} prefix="valeur" submitLabel={tr("Créer la valeur", "Create value")} placeholder="P1" english={english} />
          </div>
        )}
      </Panel>
      <Panel title={tr("Modèles de ventilation", "Allocation templates")}>
        {templates.length === 0 ? (
          <p role="status" className="text-muted-foreground">{tr("Aucun modèle. Un modèle mémorise des poids pour les réutiliser.", "No template yet. A template stores weights for reuse.")}</p>
        ) : (
          <ul className="divide-y">
            {templates.map(template => (
              <li key={template.id} className="py-2">
                <p className="font-medium">{template.name}</p>
                <p className="text-muted-foreground text-sm">{template.weights.map(w => `${codes.get(w.value_id) ?? "?"} × ${w.weight}`).join(" · ")}</p>
              </li>
            ))}
          </ul>
        )}
        {actions && values.length > 0 && (
          <details className="mt-4 border-t pt-4">
            <summary className="text-primary cursor-pointer text-sm font-medium">{tr("Nouveau modèle", "New template")}</summary>
            <div className="mt-3">
              <ActionForm action={actions.createTemplate} submitLabel={tr("Créer le modèle", "Create template")} pendingLabel={tr("Enregistrement…", "Saving…")} resetOnSuccess>
                <Field id="modele-nom" name="name" label={tr("Nom du modèle", "Template name")} required maxLength={120} />
                <WeightFields values={values} idPrefix="modele" />
              </ActionForm>
            </div>
          </details>
        )}
      </Panel>
    </section>
  );
}
