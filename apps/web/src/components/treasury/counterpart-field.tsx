"use client";

import { useEffect, useRef, useState } from "react";

import { Field, SelectField } from "@/components/forms/field";
import { Button } from "@/components/ui/button";
import type { CounterpartSuggestion } from "@/lib/actions/treasury";
import { suggestCounterpartsAction } from "@/lib/actions/treasury";
import { formatDate } from "@/lib/format";
import type { Locale } from "@/lib/i18n/config";
import { interpolate } from "@/lib/i18n/interpolate";

/** Délai après la dernière frappe avant de demander des suggestions. */
const DEBOUNCE_MS = 400;
/** Longueur minimale du libellé (un mot significatif fait au moins trois lettres). */
const MIN_LENGTH = 3;

type Labels = {
  label: string;
  counterpart: string;
  counterpartHint: string;
  title: string;
  use: string;
  explain: string;
  note: string;
  error: string;
  applied: string;
};

type State =
  | { status: "idle" }
  | { status: "ok"; items: CounterpartSuggestion[] }
  | { status: "error" };

/**
 * Libellé et compte de contrepartie d'un mouvement de trésorerie, avec les comptes
 * déjà utilisés par le dossier pour des libellés proches (L5b). Une suggestion n'est
 * jamais appliquée d'elle-même : le bouton « Utiliser » sélectionne le compte dans la
 * liste, que la personne peut encore changer avant d'enregistrer.
 */
export function CounterpartField({
  companyId,
  accounts,
  locale,
  labels,
}: {
  companyId: string;
  accounts: { value: string; label: string }[];
  locale: Locale;
  labels: Labels;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const selectRef = useRef<HTMLSelectElement>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const request = useRef(0);
  const [state, setState] = useState<State>({ status: "idle" });
  const [applied, setApplied] = useState<string | null>(null);

  function schedule() {
    if (timer.current) clearTimeout(timer.current);
    setApplied(null);
    const input = inputRef.current;
    const label = input?.value.trim() ?? "";
    const kindField = input?.form?.elements.namedItem("kind");
    const kind = kindField instanceof HTMLSelectElement ? kindField.value : "";
    if (label.length < MIN_LENGTH || !kind) {
      request.current += 1;
      setState({ status: "idle" });
      return;
    }
    timer.current = setTimeout(async () => {
      const id = ++request.current;
      try {
        const result = await suggestCounterpartsAction(companyId, label, kind);
        if (id === request.current) setState(result);
      } catch {
        // Réseau ou serveur indisponible : dit à l'écran, la saisie manuelle reste possible.
        if (id === request.current) setState({ status: "error" });
      }
    }, DEBOUNCE_MS);
  }

  // Le type de mouvement (entrée ou sortie) change l'historique pertinent ; un
  // formulaire réinitialisé après l'enregistrement efface les suggestions.
  useEffect(() => {
    const form = inputRef.current?.form;
    if (!form) return;
    const onChange = (event: Event) => {
      if (event.target instanceof HTMLSelectElement && event.target.name === "kind") schedule();
    };
    const onReset = () => {
      if (timer.current) clearTimeout(timer.current);
      request.current += 1;
      setState({ status: "idle" });
      setApplied(null);
    };
    form.addEventListener("change", onChange);
    form.addEventListener("reset", onReset);
    return () => {
      form.removeEventListener("change", onChange);
      form.removeEventListener("reset", onReset);
      if (timer.current) clearTimeout(timer.current);
    };
    // schedule ne lit que des refs et des setters stables.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function use(suggestion: CounterpartSuggestion) {
    const select = selectRef.current;
    if (!select) return;
    select.value = suggestion.account_id;
    select.focus();
    setApplied(`${suggestion.account_number} — ${suggestion.account_label}`);
  }

  const items = state.status === "ok" ? state.items : [];
  return (
    <>
      <Field
        ref={inputRef}
        id="treasury-movement-label"
        label={labels.label}
        name="label"
        required
        maxLength={200}
        autoComplete="off"
        onInput={schedule}
      />
      <SelectField
        ref={selectRef}
        label={labels.counterpart}
        name="counterpart_account_id"
        required
        hint={labels.counterpartHint}
        options={accounts}
      />
      <div aria-live="polite" className="flex flex-col gap-2">
        {state.status === "error" ? <p className="text-muted-foreground text-xs">{labels.error}</p> : null}
        {items.length > 0 ? (
          <section aria-label={labels.title} className="flex flex-col gap-2 rounded-lg border bg-muted/30 p-3">
            <h3 className="font-medium text-sm">{labels.title}</h3>
            <ul className="flex flex-col gap-2">
              {items.map((item) => (
                <li key={item.account_id} className="flex flex-wrap items-center justify-between gap-2 text-sm">
                  <div className="min-w-0">
                    <p className="break-words">
                      <span className="font-mono">{item.account_number}</span> {item.account_label}
                    </p>
                    <p className="break-words text-muted-foreground text-xs">
                      {interpolate(labels.explain, {
                        n: item.uses,
                        example: item.example_label,
                        date: formatDate(item.example_date, locale),
                      })}
                    </p>
                  </div>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    className="min-h-11"
                    aria-label={`${labels.use} ${item.account_number} ${item.account_label}`}
                    onClick={() => use(item)}
                  >
                    {labels.use}
                  </Button>
                </li>
              ))}
            </ul>
            <p className="text-muted-foreground text-xs">{labels.note}</p>
          </section>
        ) : null}
        {applied ? <p className="text-xs">{interpolate(labels.applied, { account: applied })}</p> : null}
      </div>
    </>
  );
}
