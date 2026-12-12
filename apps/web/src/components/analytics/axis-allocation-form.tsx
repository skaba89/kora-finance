import { ActionForm } from "@/components/forms/action-form";
import { Field, SelectField } from "@/components/forms/field";
import type { ActionState } from "@/lib/actions/state";

export type AxisValue = { id: string; code: string; label: string };
export type AxisTemplate = { id: string; name: string; weights: { value_id: string; weight: number }[] };

/** Un champ de poids par valeur de l'axe (vide = valeur non concernée). */
export function WeightFields({ values, idPrefix, weights }: { values: AxisValue[]; idPrefix: string; weights?: Record<string, number> }) {
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {values.map(value => (
        <Field key={value.id} id={`${idPrefix}-${value.id}`} name={`poids_${value.id}`} label={`${value.code} — ${value.label}`} type="number" min={0} max={1000000} step={1} inputMode="numeric" defaultValue={weights?.[value.id]} />
      ))}
    </div>
  );
}

/**
 * Ventilation d'une ligne sur un axe, par poids saisis ou par modèle. Avec
 * `correction`, les poids courants sont proposés et le motif est obligatoire.
 */
export function AxisAllocationForm({ action, lineId, values, templates, english, correction }: {
  action: (state: ActionState, formData: FormData) => Promise<ActionState>;
  lineId: string;
  values: AxisValue[];
  templates: AxisTemplate[];
  english: boolean;
  correction?: { weights: Record<string, number> };
}) {
  const tr = (fr: string, en: string) => (english ? en : fr);
  return (
    <ActionForm
      action={action}
      submitLabel={correction ? tr("Enregistrer la correction", "Save correction") : tr("Ventiler sur l'axe", "Allocate on axis")}
      pendingLabel={tr("Enregistrement…", "Saving…")}
    >
      {templates.length > 0 && (
        <SelectField
          id={`modele-${lineId}`}
          name="template_id"
          label={tr("Modèle de ventilation", "Allocation template")}
          defaultValue=""
          hint={tr("Un modèle choisi remplace les poids saisis ci-dessous.", "A selected template replaces the weights entered below.")}
          options={[{ value: "", label: tr("Aucun : poids saisis ci-dessous", "None: weights entered below") }, ...templates.map(t => ({ value: t.id, label: t.name }))]}
        />
      )}
      <p className="text-muted-foreground text-sm">{tr("Poids entiers (ex. 60 et 40). Le montant de la ligne est réparti exactement sur cet axe ; le grand livre et les autres axes ne changent pas.", "Whole-number weights (e.g. 60 and 40). The line amount is split exactly on this axis; the ledger and other axes do not change.")}</p>
      <WeightFields values={values} idPrefix={`axe-${lineId}`} weights={correction?.weights} />
      {correction && <Field id={`motif-axe-${lineId}`} name="reason" label={tr("Motif (conservé dans l'audit)", "Reason (kept in the audit log)")} required minLength={3} maxLength={500} />}
    </ActionForm>
  );
}
