"use client";

import { useEffect, useRef, useState, useTransition } from "react";

import { Field, SelectField } from "@/components/forms/field";
import {
  ColumnsPreview,
  ImportAssistantColumns,
  type JournalChoice,
  type OpeningDraft,
  type YearChoice,
} from "@/components/ledger/import-assistant-columns";
import { ImportAssistantSimulation } from "@/components/ledger/import-assistant-simulation";
import { type AccountChoice, ImportAssistantValues } from "@/components/ledger/import-assistant-values";
import { ImportCancelSection } from "@/components/ledger/import-cancel-section";
import { ImportConfirmSection } from "@/components/ledger/import-confirm-section";
import { ImportIssuesView } from "@/components/ledger/import-issues-view";
import { Button } from "@/components/ui/button";
import type {
  deleteProfileAction,
  depositSourceAction,
  inspectSourceAction,
  Opening,
  ReadOptions,
  saveProfileAction,
  simulateSourceAction,
  stageMappingAction,
} from "@/lib/actions/import-assistant";
import type { ImportCancelState, ImportConfirmState } from "@/lib/actions/imports";
import type { components } from "@/lib/api/schema";
import { formatDateTime } from "@/lib/format";
import type { Locale } from "@/lib/i18n/config";
import type { fr } from "@/lib/i18n/fr";
import { interpolate } from "@/lib/i18n/interpolate";
import {
  buildConfig,
  type Delimiter,
  type Draft,
  draftFromConfig,
  type Encoding,
  initialDraft,
  type Inspection,
  type Kind,
  type MappingConfig,
  type MappingProfile,
  type Missing,
  type Simulation,
} from "@/lib/import-mapping";

const STEPS = ["file", "columns", "values", "simulation", "confirm"] as const;
type Step = (typeof STEPS)[number];
type Problem = { message: string; errors: string[]; expired: boolean };
type Prepared = { batchId: string; expiresAt: string; report: components["schemas"]["ImportReportOut"] };
type Bound<F> = F extends (companyId: string, ...rest: infer A) => infer R ? (...rest: A) => R : never;

export type AssistantActions = {
  deposit: Bound<typeof depositSourceAction>;
  inspect: Bound<typeof inspectSourceAction>;
  simulate: Bound<typeof simulateSourceAction>;
  stage: Bound<typeof stageMappingAction>;
  saveProfile: Bound<typeof saveProfileAction>;
  deleteProfile: Bound<typeof deleteProfileAction>;
  confirm: (batchId: string) => Promise<ImportConfirmState>;
  cancel: (batchId: string) => Promise<ImportCancelState>;
};

const DELIMITERS: [Delimiter, keyof typeof fr.imports.assistant.delimiters][] = [
  [";", "semicolon"],
  [",", "comma"],
  ["\t", "tab"],
  ["|", "pipe"],
];

/**
 * Assistant de migration : fichier → colonnes → comptes et journaux → simulation →
 * confirmation. Tout l'état de saisie reste dans le navigateur : une erreur (réseau,
 * fichier expiré, référence modifiée) n'efface jamais les correspondances déjà faites.
 */
export function ImportAssistant({ actions, accounts, journals, years, profiles, companyId, labels, locale }: {
  actions: AssistantActions;
  accounts: AccountChoice[];
  journals: JournalChoice[];
  years: YearChoice[];
  profiles: MappingProfile[];
  companyId: string;
  labels: typeof fr.imports;
  locale: Locale;
}) {
  const t = labels.assistant;
  const [step, setStep] = useState<Step>("file");
  const [kind, setKind] = useState<Kind>("journal");
  const [file, setFile] = useState<File | null>(null);
  const [sourceId, setSourceId] = useState<string | null>(null);
  const [inspection, setInspection] = useState<Inspection | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [opening, setOpening] = useState<OpeningDraft>({
    fiscalYearId: years[0]?.id ?? "",
    journal: journals.find((journal) => journal.opening)?.code ?? "",
    label: t.openingDefault,
  });
  const [read, setRead] = useState<ReadOptions | null>(null);
  const [profile, setProfile] = useState<MappingProfile | null>(null);
  const [missingColumns, setMissingColumns] = useState<string[]>([]);
  const [profileName, setProfileName] = useState("");
  const [profileNotice, setProfileNotice] = useState("");
  const [simulation, setSimulation] = useState<Simulation | null>(null);
  const [acknowledged, setAcknowledged] = useState(false);
  const [prepared, setPrepared] = useState<Prepared | null>(null);
  const [confirmation, setConfirmation] = useState<components["schemas"]["ImportConfirmationOut"] | null>(null);
  const [cancellation, setCancellation] = useState<components["schemas"]["ImportCancellationOut"] | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [pending, startTransition] = useTransition();
  const headingRef = useRef<HTMLHeadingElement>(null);
  const problemRef = useRef<HTMLDivElement>(null);
  const previousStep = useRef<Step>(step);

  // Au changement d'étape, le focus suit le nouveau titre (clavier, lecteur d'écran).
  useEffect(() => {
    if (previousStep.current !== step) headingRef.current?.focus();
    previousStep.current = step;
  }, [step]);
  useEffect(() => {
    if (problem) problemRef.current?.focus();
  }, [problem]);

  const run = (task: () => Promise<void>) => {
    setProblem(null);
    startTransition(async () => {
      try {
        await task();
      } catch {
        // Réseau coupé pendant l'envoi : la saisie est intacte, l'étape se relance.
        setProblem({ message: t.networkError, errors: [], expired: false });
      }
    });
  };

  const adopt = (found: Inspection, keep: Draft | null) => {
    setInspection(found);
    setRead({ encoding: found.encoding, delimiter: found.delimiter, sheet: found.sheet, header_row: found.header_row });
    setSimulation(null);
    const reusable = keep && keep.kind === kind && inspection ? buildConfig(keep, inspection).config : null;
    if (!reusable) {
      setDraft(initialDraft(kind, found));
      setMissingColumns([]);
      return;
    }
    const restored = draftFromConfig(reusable, found);
    setDraft(restored.missing.length > 0 ? initialDraft(kind, found) : restored.draft);
    setMissingColumns([]);
  };

  const deposit = () =>
    run(async () => {
      if (!file) return setProblem({ message: labels.noFile, errors: [], expired: false });
      const data = new FormData();
      data.set("file", file);
      const result = await actions.deposit(kind, data);
      if (result.status === "error") return setProblem(result);
      setSourceId(result.sourceId);
      setPrepared(null);
      adopt(result.inspection, draft);
      setStep("columns");
    });

  const reread = () =>
    run(async () => {
      if (!sourceId || !read) return;
      const result = await actions.inspect(sourceId, kind, read);
      if (result.status === "error") return setProblem(result);
      adopt(result.inspection, draft);
    });

  const applyProfile = (id: string) => {
    const chosen = profiles.find((candidate) => candidate.id === id) ?? null;
    setProfile(chosen);
    setProfileNotice("");
    setSimulation(null);
    if (!inspection) return;
    if (!chosen?.config) {
      setDraft(initialDraft(kind, inspection));
      setMissingColumns([]);
      return;
    }
    const applied = draftFromConfig(chosen.config, inspection);
    setDraft(applied.draft);
    setMissingColumns(applied.missing);
    setProfileName(chosen.name);
  };

  const built = draft && inspection ? buildConfig(draft, inspection) : null;
  const missing = (built?.missing ?? []).map((name: Missing) =>
    name in t.fields ? t.fields[name as keyof typeof t.fields] : t.missingLabels[name as keyof typeof t.missingLabels],
  );
  const openingReady = kind === "journal" || Boolean(opening.fiscalYearId && opening.journal && opening.label.trim());
  const openingBody: Opening | null =
    kind === "opening_balance"
      ? { fiscal_year_id: opening.fiscalYearId, journal: opening.journal, label: opening.label.trim() }
      : null;

  /** La simulation sert deux étapes : elle liste les valeurs, puis contrôle l'ensemble. */
  const simulate = (next: Step) =>
    run(async () => {
      if (!sourceId || !built?.config) return;
      const result = await actions.simulate(sourceId, built.config, openingBody);
      if (result.status === "error") return setProblem(result);
      setSimulation(result.simulation);
      setAcknowledged(false);
      setStep(next);
    });

  const prepare = () =>
    run(async () => {
      if (!sourceId || !built?.config) return;
      const result = await actions.stage(sourceId, built.config, openingBody, profile?.id ?? null, acknowledged);
      if (result.status === "error") return setProblem(result);
      setPrepared({ batchId: result.batchId, expiresAt: result.expiresAt, report: result.report });
      setConfirmation(null);
      setCancellation(null);
      setStep("confirm");
    });

  const save = (config: MappingConfig, existing: MappingProfile | null) =>
    run(async () => {
      const result = await actions.saveProfile(
        profileName.trim(),
        config,
        existing ? { id: existing.id, version: existing.version } : null,
      );
      if (result.status === "error") return setProblem(result);
      setProfile(result.profile);
      setProfileNotice(interpolate(t.profileSaved, { version: result.profile.version }));
    });

  const removeProfile = () => {
    if (!profile || !window.confirm(t.deleteProfileConfirm)) return;
    run(async () => {
      const result = await actions.deleteProfile(profile.id);
      if (result.status === "error") return setProblem(result);
      setProfile(null);
    });
  };

  const confirm = () =>
    run(async () => {
      if (!prepared) return;
      const result = await actions.confirm(prepared.batchId);
      if (result.status === "error") return setProblem({ message: result.message, errors: [], expired: false });
      if (result.status === "success") setConfirmation(result.confirmation);
    });

  const cancel = () =>
    run(async () => {
      if (!prepared) return;
      const result = await actions.cancel(prepared.batchId);
      if (result.status === "error") return setProblem({ message: result.message, errors: [], expired: false });
      if (result.status === "success") setCancellation(result.cancellation);
    });

  const restart = () => {
    setStep("file");
    setSourceId(null);
    setPrepared(null);
    setProblem(null);
  };

  const position = STEPS.indexOf(step);
  // Une fois l'import préparé, le fichier source a été remplacé : on annule ou on termine.
  const reachable = (index: number) => index < position && step !== "confirm" && !pending;
  const compatible = profiles.filter((candidate) => candidate.kind === kind);

  return (
    <div className="space-y-4">
      <p className="text-muted-foreground text-sm">{t.intro}</p>
      <ol aria-label={t.stepsLabel} className="flex flex-wrap gap-2 text-sm">
        {STEPS.map((name, index) => (
          <li key={name} aria-current={name === step ? "step" : undefined}>
            {reachable(index) ? (
              <button
                type="button"
                aria-label={`${t.backTo} ${index + 1} : ${t.steps[name]}`}
                onClick={() => { setProblem(null); setStep(name); }}
                className="focus-visible:ring-ring/50 min-h-11 rounded-lg border px-3 underline focus-visible:ring-[3px]"
              >
                {index + 1}. {t.steps[name]}
              </button>
            ) : (
              <span className={`flex min-h-11 items-center rounded-lg border px-3 ${name === step ? "border-primary font-semibold" : "text-muted-foreground"}`}>
                {index + 1}. {t.steps[name]}
              </span>
            )}
          </li>
        ))}
      </ol>

      {problem ? (
        <div ref={problemRef} role="alert" tabIndex={-1} className="border-destructive space-y-2 rounded-lg border p-3 text-sm outline-none focus-visible:ring-3">
          <p>{problem.message}</p>
          {problem.errors.length > 0 ? <ul className="list-disc pl-5">{problem.errors.map((error) => <li key={error}>{error}</li>)}</ul> : null}
          {problem.expired && file ? (
            <Button type="button" variant="outline" className="min-h-11" disabled={pending} onClick={deposit}>{t.depositAgain}</Button>
          ) : null}
        </div>
      ) : null}

      <section aria-labelledby="assistant-etape" aria-busy={pending} className="bg-card space-y-6 rounded-xl border p-4 sm:p-6">
        <h2 id="assistant-etape" ref={headingRef} tabIndex={-1} className="text-lg font-semibold outline-none">
          {position + 1}. {t.steps[step]}
        </h2>

        {step === "file" ? (
          <form className="space-y-4" onSubmit={(event) => { event.preventDefault(); deposit(); }}>
            <fieldset className="space-y-1">
              <legend className="text-sm font-medium">{t.kind}</legend>
              {(["journal", "opening_balance"] as const).map((value) => (
                <label key={value} className="flex min-h-11 items-center gap-2 text-sm">
                  <input type="radio" name="type-import" value={value} checked={kind === value} onChange={() => { setKind(value); setProfile(null); }} className="size-5" />
                  {t.kinds[value]}
                </label>
              ))}
            </fieldset>
            <Field
              name="fichier-source"
              type="file"
              accept=".csv,.txt,.xlsx"
              label={t.file}
              hint={file ? `${t.depositHint} (${file.name})` : t.depositHint}
              required={file === null}
              className="min-h-11"
              onChange={(event) => {
                const chosen = event.currentTarget.files?.[0] ?? null;
                event.currentTarget.setCustomValidity(chosen && chosen.size > 10 * 1024 * 1024 ? labels.tooLarge : "");
                setFile(chosen);
              }}
            />
            <Button type="submit" className="min-h-11" disabled={pending}>{pending ? t.working : t.deposit}</Button>
          </form>
        ) : null}

        {step === "columns" && inspection && draft && read ? (
          <>
            <fieldset className="min-w-0 space-y-3">
              <legend className="font-semibold">{t.reading}</legend>
              <p className="text-sm">{interpolate(t.rowsFound, { n: inspection.rows })}</p>
              {!inspection.encoding_certain || !inspection.delimiter_certain ? <p className="text-sm font-medium">{t.uncertain}</p> : null}
              <div className="grid gap-4 sm:grid-cols-3">
                {inspection.encoding ? (
                  <>
                    <SelectField
                      name="encodage"
                      label={t.encoding}
                      options={Object.entries(t.encodings).map(([value, label]) => ({ value, label }))}
                      value={read.encoding ?? ""}
                      onChange={(event) => setRead({ ...read, encoding: event.target.value as Encoding })}
                    />
                    <SelectField
                      name="separateur-colonnes"
                      label={t.delimiter}
                      options={DELIMITERS.map(([value, name]) => ({ value, label: t.delimiters[name] }))}
                      value={read.delimiter ?? ""}
                      onChange={(event) => setRead({ ...read, delimiter: event.target.value as Delimiter })}
                    />
                  </>
                ) : (
                  <SelectField
                    name="feuille"
                    label={t.sheet}
                    options={inspection.sheets.map((name, index) => ({ value: String(index), label: name }))}
                    value={String(read.sheet)}
                    // L'en-tête d'une autre feuille est à détecter à nouveau.
                    onChange={(event) => setRead({ ...read, sheet: Number(event.target.value), header_row: null })}
                  />
                )}
                <Field
                  name="ligne-entete"
                  type="number"
                  min={1}
                  label={t.headerRow}
                  value={read.header_row ?? ""}
                  onChange={(event) => setRead({ ...read, header_row: event.target.value === "" ? null : Number(event.target.value) })}
                />
              </div>
              <Button type="button" variant="outline" className="min-h-11" disabled={pending} onClick={reread}>{pending ? t.working : t.reread}</Button>
            </fieldset>
            <ColumnsPreview inspection={inspection} labels={t} />
            {compatible.length > 0 ? (
              <div className="space-y-2">
                <SelectField
                  name="profil"
                  label={t.profile}
                  options={[
                    { value: "", label: t.noProfile },
                    ...compatible.map((candidate) => ({
                      value: candidate.id,
                      label: candidate.config ? candidate.name : interpolate(t.profileObsolete, { name: candidate.name }),
                    })),
                  ]}
                  value={profile?.id ?? ""}
                  onChange={(event) => applyProfile(event.target.value)}
                />
                {profile ? <Button type="button" variant="outline" className="min-h-11" disabled={pending} onClick={removeProfile}>{t.deleteProfile}</Button> : null}
                {missingColumns.length > 0 ? <p role="alert" className="text-destructive text-sm">{interpolate(t.profileMissing, { columns: missingColumns.join(", ") })}</p> : null}
              </div>
            ) : null}
            <ImportAssistantColumns
              draft={draft}
              inspection={inspection}
              journals={journals}
              years={years}
              opening={opening}
              onDraft={setDraft}
              onOpening={setOpening}
              labels={t}
            />
            <p role="status" className="text-sm">{missing.length > 0 ? interpolate(t.missing, { fields: missing.join(", ") }) : ""}</p>
            <Button type="button" className="min-h-11" disabled={pending || !built?.config || !openingReady} onClick={() => simulate("values")}>
              {pending ? t.working : t.next}
            </Button>
          </>
        ) : null}

        {step === "values" && simulation && draft ? (
          <>
            <ImportAssistantValues
              accounts={accounts}
              journals={journals}
              accountMatches={simulation.accounts}
              journalMatches={simulation.journals}
              accountChoices={draft.accounts}
              journalChoices={draft.journals}
              onAccounts={(choices) => setDraft({ ...draft, accounts: choices })}
              onJournals={(choices) => setDraft({ ...draft, journals: choices })}
              labels={t}
            />
            <Button type="button" className="min-h-11" disabled={pending} onClick={() => simulate("simulation")}>{pending ? t.working : t.simulate}</Button>
          </>
        ) : null}

        {step === "simulation" && simulation ? (
          <>
            <ImportAssistantSimulation simulation={simulation} locale={locale} labels={t} />
            {built?.config ? (
              <fieldset className="min-w-0 space-y-3 rounded-lg border p-3">
                <legend className="px-1 text-sm font-semibold">{t.saveProfile}</legend>
                <Field name="nom-profil" label={t.profileName} maxLength={80} value={profileName} onChange={(event) => setProfileName(event.target.value)} />
                <div className="flex flex-wrap gap-2">
                  {profile ? (
                    <Button type="button" variant="outline" className="min-h-11" disabled={pending || !profileName.trim()} onClick={() => save(built.config, profile)}>{t.updateProfile}</Button>
                  ) : null}
                  <Button type="button" variant="outline" className="min-h-11" disabled={pending || !profileName.trim()} onClick={() => save(built.config, null)}>{t.saveAsNew}</Button>
                </div>
                <p role="status" className="text-sm">{profileNotice}</p>
              </fieldset>
            ) : null}
            {simulation.ready ? (
              <div className="space-y-3">
                {simulation.warning_count > 0 ? (
                  <label className="flex min-h-11 items-center gap-2 text-sm">
                    <input type="checkbox" checked={acknowledged} onChange={(event) => setAcknowledged(event.target.checked)} className="size-5" />
                    {t.acknowledge}
                  </label>
                ) : null}
                <p className="text-muted-foreground text-sm">{t.prepareHint}</p>
                <Button type="button" className="min-h-11" disabled={pending || (simulation.warning_count > 0 && !acknowledged)} onClick={prepare}>
                  {pending ? t.working : t.prepare}
                </Button>
              </div>
            ) : null}
          </>
        ) : null}

        {step === "confirm" && prepared ? (
          <>
            <p role="status" className="font-semibold">{prepared.report.valid ? t.prepared : t.preparedInvalid}</p>
            <p className="text-muted-foreground text-sm">{labels.expires} {formatDateTime(prepared.expiresAt, locale)}</p>
            <ImportIssuesView issues={prepared.report.issues} remaining={0} truncated={false} loadingMore={false} onLoadMore={() => {}} labels={labels} />
            {prepared.report.valid && cancellation === null ? (
              <ImportConfirmSection confirmation={confirmation} error={null} confirming={pending} onConfirm={confirm} companyId={companyId} labels={labels} locale={locale} />
            ) : null}
            <ImportCancelSection cancellation={cancellation} error={null} cancelling={pending} onCancel={cancel} labels={labels} />
            {confirmation || cancellation ? <Button type="button" variant="outline" className="min-h-11" onClick={restart}>{t.restart}</Button> : null}
          </>
        ) : null}
      </section>
    </div>
  );
}
