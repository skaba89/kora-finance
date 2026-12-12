"use client";

import { Field, SelectField } from "@/components/forms/field";
import type { fr } from "@/lib/i18n/fr";
import { interpolate } from "@/lib/i18n/interpolate";
import {
  type AmountMode,
  amountFields,
  DATE_FORMATS,
  DECIMAL_SEPARATORS,
  type Draft,
  type Field as SourceField,
  type Inspection,
  requiredFields,
  selectAmountMode,
  selectColumn,
  THOUSANDS_SEPARATORS,
} from "@/lib/import-mapping";

export type JournalChoice = { code: string; label: string; opening: boolean };
export type YearChoice = { id: string; label: string };
export type OpeningDraft = { fiscalYearId: string; journal: string; label: string };
type Labels = typeof fr.imports.assistant;

export function columnLabel(inspection: Inspection, index: number, t: Labels): string {
  return inspection.columns[index]?.header || interpolate(t.columnN, { n: index + 1 });
}

/** Aperçu : en-têtes reconnus et premières valeurs, pour vérifier le découpage. */
export function ColumnsPreview({ inspection, labels: t }: { inspection: Inspection; labels: Labels }) {
  return (
    <div role="region" aria-label={t.preview} tabIndex={0} className="overflow-x-auto rounded-lg border">
      <table className="w-full text-left text-sm">
        <caption className="sr-only">{t.preview}</caption>
        <thead>
          <tr>
            {inspection.columns.map((column) => (
              <th key={column.index} scope="col" className="p-2 whitespace-nowrap">
                {columnLabel(inspection, column.index, t)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {[0, 1, 2].map((sample) => (
            <tr key={sample} className="border-t">
              {inspection.columns.map((column) => (
                <td key={column.index} className="text-muted-foreground p-2 whitespace-nowrap">
                  {column.samples[sample] ?? "—"}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Check({ name, label, hint, checked, onChange }: {
  name: string;
  label: string;
  hint?: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}) {
  return (
    <div>
      <label className="flex min-h-11 items-center gap-2 text-sm">
        <input
          type="checkbox"
          name={name}
          checked={checked}
          onChange={(event) => onChange(event.target.checked)}
          aria-describedby={hint ? `${name}-aide` : undefined}
          className="size-5"
        />
        {label}
      </label>
      {hint ? <p id={`${name}-aide`} className="text-muted-foreground text-xs">{hint}</p> : null}
    </div>
  );
}

/** Étape « colonnes » : chaque choix est modifiable ; un choix ambigu reste vide. */
export function ImportAssistantColumns({ draft, inspection, journals, years, opening, onDraft, onOpening, labels: t }: {
  draft: Draft;
  inspection: Inspection;
  journals: JournalChoice[];
  years: YearChoice[];
  opening: OpeningDraft;
  onDraft: (draft: Draft) => void;
  onOpening: (opening: OpeningDraft) => void;
  labels: Labels;
}) {
  const journal = draft.kind === "journal";
  const required = requiredFields(draft);
  const set = (patch: Partial<Draft>) => onDraft({ ...draft, ...patch });
  const columnOptions = (optional: boolean) => [
    { value: "", label: optional ? t.none : t.choose },
    ...inspection.columns.map((column) => ({ value: String(column.index), label: columnLabel(inspection, column.index, t) })),
  ];
  const column = (field: SourceField, optional = false) => (
    <SelectField
      key={field}
      name={`colonne-${field}`}
      label={t.fields[field]}
      options={columnOptions(optional)}
      value={draft.columns[field] === undefined ? "" : String(draft.columns[field])}
      onChange={(event) =>
        onDraft(selectColumn(draft, inspection, field, event.target.value === "" ? undefined : Number(event.target.value)))
      }
    />
  );
  const separators = (values: readonly (keyof Labels["separators"])[]) => [
    { value: "", label: t.choose },
    ...values.map((value) => ({ value, label: t.separators[value] })),
  ];
  const openingJournals = journals.filter((choice) => choice.opening);
  const dateChoices = draft.columns.date === undefined ? 0 : (inspection.columns[draft.columns.date]?.date_formats.length ?? 0);

  return (
    <div className="space-y-6">
      {!journal ? (
        <fieldset className="min-w-0 space-y-3">
          <legend className="font-semibold">{t.opening}</legend>
          <p className="text-muted-foreground text-sm">{t.openingHint}</p>
          {years.length === 0 || openingJournals.length === 0 ? (
            <p role="alert" className="border-destructive rounded-lg border p-3 text-sm">{t.noOpening}</p>
          ) : (
            <div className="grid gap-4 sm:grid-cols-3">
              <SelectField
                name="exercice"
                label={t.fiscalYear}
                options={years.map((year) => ({ value: year.id, label: year.label }))}
                value={opening.fiscalYearId}
                onChange={(event) => onOpening({ ...opening, fiscalYearId: event.target.value })}
              />
              <SelectField
                name="journal-ouverture"
                label={t.openingJournal}
                options={openingJournals.map(({ code, label }) => ({ value: code, label: `${code} — ${label}` }))}
                value={opening.journal}
                onChange={(event) => onOpening({ ...opening, journal: event.target.value })}
              />
              <Field
                name="libelle-ouverture"
                label={t.openingLabel}
                maxLength={200}
                value={opening.label}
                onChange={(event) => onOpening({ ...opening, label: event.target.value })}
              />
            </div>
          )}
        </fieldset>
      ) : null}

      <fieldset className="min-w-0 space-y-3">
        <legend className="font-semibold">{t.mapping}</legend>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {journal ? (
            <SelectField
              name="journal-unique"
              label={t.fixedJournal}
              options={[
                { value: "", label: t.fixedJournalNone },
                ...journals.map(({ code, label }) => ({ value: code, label: `${code} — ${label}` })),
              ]}
              value={draft.fixedJournal}
              onChange={(event) => set({ fixedJournal: event.target.value })}
            />
          ) : null}
          {required.filter((field) => !amountFields(draft.amountMode).includes(field)).map((field) => column(field))}
          {!journal ? column("label", true) : null}
          {journal ? (
            <SelectField
              name="format-date"
              label={t.dateFormat}
              options={[{ value: "", label: t.choose }, ...DATE_FORMATS.map((value) => ({ value, label: value }))]}
              value={draft.dateFormat}
              hint={draft.dateFormat === "" && dateChoices > 1 ? t.dateHint : undefined}
              onChange={(event) => set({ dateFormat: event.target.value as Draft["dateFormat"] })}
            />
          ) : null}
          <SelectField
            name="presentation-montants"
            label={t.amountMode}
            options={Object.entries(t.amountModes).map(([value, label]) => ({ value, label }))}
            value={draft.amountMode}
            onChange={(event) => onDraft(selectAmountMode(draft, inspection, event.target.value as AmountMode))}
          />
          {amountFields(draft.amountMode).map((field) => column(field))}
          {draft.amountMode === "signed" ? (
            <SelectField
              name="signe-positif"
              label={t.positiveIs}
              options={[{ value: "debit", label: t.debit }, { value: "credit", label: t.credit }]}
              value={draft.positiveIs}
              onChange={(event) => set({ positiveIs: event.target.value as Draft["positiveIs"] })}
            />
          ) : null}
          {draft.amountMode === "amount_direction" ? (
            <>
              <Field name="valeurs-debit" label={t.debitValues} hint={t.valuesHint} value={draft.debitValues} onChange={(event) => set({ debitValues: event.target.value })} />
              <Field name="valeurs-credit" label={t.creditValues} value={draft.creditValues} onChange={(event) => set({ creditValues: event.target.value })} />
            </>
          ) : null}
          <SelectField
            name="separateur-decimales"
            label={t.decimal}
            options={separators(DECIMAL_SEPARATORS)}
            value={draft.decimal}
            hint={t.amountHint}
            onChange={(event) => set({ decimal: event.target.value as Draft["decimal"] })}
          />
          <SelectField
            name="separateur-milliers"
            label={t.thousands}
            options={separators(THOUSANDS_SEPARATORS)}
            value={draft.thousands}
            onChange={(event) => set({ thousands: event.target.value as Draft["thousands"] })}
          />
          {journal ? (
            <SelectField
              name="cle-ecriture"
              label={t.entryKey}
              options={Object.entries(t.entryKeys).map(([value, label]) => ({ value, label }))}
              value={draft.entryKey}
              hint={t.entryKeyHint}
              onChange={(event) => set({ entryKey: event.target.value as Draft["entryKey"] })}
            />
          ) : null}
        </div>
      </fieldset>

      <fieldset className="min-w-0 space-y-1">
        <legend className="font-semibold">{t.options}</legend>
        <Check name="ignorer-zero" label={t.ignoreZeroRows} checked={draft.ignoreZeroRows} onChange={(ignoreZeroRows) => set({ ignoreZeroRows })} />
        <Check name="ignorer-sans-compte" label={t.ignoreRowsWithoutAccount} checked={draft.ignoreRowsWithoutAccount} onChange={(ignoreRowsWithoutAccount) => set({ ignoreRowsWithoutAccount })} />
        {!journal ? (
          <Check name="regrouper" label={t.aggregateAccounts} hint={t.aggregateHint} checked={draft.aggregateAccounts} onChange={(aggregateAccounts) => set({ aggregateAccounts })} />
        ) : null}
      </fieldset>
    </div>
  );
}
