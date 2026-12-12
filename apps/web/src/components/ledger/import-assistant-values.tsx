"use client";

import { useId, useState } from "react";

import type { JournalChoice } from "@/components/ledger/import-assistant-columns";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { components } from "@/lib/api/schema";
import type { fr } from "@/lib/i18n/fr";
import { interpolate } from "@/lib/i18n/interpolate";

type ValueMatch = components["schemas"]["ValueMatchOut"];
type Labels = typeof fr.imports.assistant;
export type AccountChoice = { number: string; label: string };
type Choices = Record<string, string>;

const PAGE = 50;

/** Valeurs à associer d'abord ; les autres restent visibles et modifiables. */
function ordered(matches: ValueMatch[]): ValueMatch[] {
  return [...matches].sort((a, b) => Number(a.status !== "unresolved") - Number(b.status !== "unresolved"));
}

function Table({ title, matches, choices, field, onSuggestion, labels: t }: {
  title: string;
  matches: ValueMatch[];
  choices: Choices;
  field: (match: ValueMatch, label: string) => React.ReactNode;
  onSuggestion?: (source: string, target: string) => void;
  labels: Labels;
}) {
  const [shown, setShown] = useState(PAGE);
  const rows = ordered(matches);
  return (
    <section aria-label={title} className="space-y-2">
      <h3 className="font-semibold">{title}</h3>
      <table className="w-full text-left text-sm">
        <thead>
          <tr>
            <th scope="col" className="p-2">{t.sourceValue}</th>
            <th scope="col" className="hidden p-2 text-right sm:table-cell">{t.occurrences}</th>
            <th scope="col" className="p-2">{t.target}</th>
          </tr>
        </thead>
        <tbody>
          {rows.slice(0, shown).map((match) => (
            <tr key={match.source} className="border-t align-top">
              <th scope="row" className="p-2 font-mono font-normal wrap-anywhere">{match.source}</th>
              <td className="hidden p-2 text-right tabular-nums sm:table-cell">{match.rows}</td>
              <td className="space-y-1 p-2">
                {field(match, interpolate(t.targetFor, { value: match.source }))}
                {onSuggestion && match.suggestion && !choices[match.source] ? (
                  <Button type="button" variant="outline" size="sm" className="min-h-11" onClick={() => onSuggestion(match.source, match.suggestion!)}>
                    {interpolate(t.useSuggestion, { value: match.suggestion })}
                  </Button>
                ) : null}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {rows.length > shown ? (
        <Button type="button" variant="outline" className="min-h-11" onClick={() => setShown(shown + PAGE)}>
          {interpolate(t.showMore, { n: rows.length - shown })}
        </Button>
      ) : null}
    </section>
  );
}

/** Étape « comptes et journaux » : aucune suggestion n'est appliquée sans un clic. */
export function ImportAssistantValues({ accounts, journals, accountMatches, journalMatches, accountChoices, journalChoices, onAccounts, onJournals, labels: t }: {
  accounts: AccountChoice[];
  journals: JournalChoice[];
  accountMatches: ValueMatch[];
  journalMatches: ValueMatch[];
  accountChoices: Choices;
  journalChoices: Choices;
  onAccounts: (choices: Choices) => void;
  onJournals: (choices: Choices) => void;
  labels: Labels;
}) {
  const listId = useId();
  const known = new Set(accounts.map((account) => account.number));
  const codes = new Set(journals.map((journal) => journal.code));
  const pending = (matches: ValueMatch[], choices: Choices, targets: Set<string>) =>
    matches.filter((match) => !targets.has(choices[match.source] || match.source)).length;
  const unresolved = pending(accountMatches, accountChoices, known) + pending(journalMatches, journalChoices, codes);
  const suggested = accountMatches.filter((match) => match.suggestion && !accountChoices[match.source]);

  return (
    <div className="space-y-6">
      <p className="text-muted-foreground text-sm">{t.valuesHintStep}</p>
      <p role="status" className="text-sm font-medium">
        {unresolved > 0 ? interpolate(t.unresolvedCount, { n: unresolved }) : t.allResolved}
      </p>
      {suggested.length > 0 ? (
        <Button
          type="button"
          variant="outline"
          className="min-h-11"
          onClick={() => onAccounts({ ...accountChoices, ...Object.fromEntries(suggested.map((match) => [match.source, match.suggestion!])) })}
        >
          {interpolate(t.useSuggestions, { n: suggested.length })}
        </Button>
      ) : null}
      {journalMatches.length > 0 ? (
        <Table
          title={t.journals}
          matches={journalMatches}
          choices={journalChoices}
          labels={t}
          field={(match, label) => (
            <select
              aria-label={label}
              className="bg-background block min-h-11 w-full rounded-lg border px-3"
              value={journalChoices[match.source] ?? (match.status === "exact" ? match.source : "")}
              onChange={(event) => onJournals({ ...journalChoices, [match.source]: event.target.value })}
            >
              <option value="">{t.choose}</option>
              {journals.map((journal) => (
                <option key={journal.code} value={journal.code}>{journal.code} — {journal.label}</option>
              ))}
            </select>
          )}
        />
      ) : null}
      <datalist id={listId}>
        {accounts.map((account) => (
          <option key={account.number} value={account.number}>{account.number} — {account.label}</option>
        ))}
      </datalist>
      <Table
        title={t.accounts}
        matches={accountMatches}
        choices={accountChoices}
        labels={t}
        onSuggestion={(source, target) => onAccounts({ ...accountChoices, [source]: target })}
        field={(match, label) => {
          const value = accountChoices[match.source] ?? (match.status === "exact" ? match.source : "");
          return (
            <>
              <Input
                aria-label={label}
                list={listId}
                inputMode="numeric"
                autoComplete="off"
                className="min-h-11"
                value={value}
                aria-invalid={value !== "" && !known.has(value) ? true : undefined}
                onChange={(event) => onAccounts({ ...accountChoices, [match.source]: event.target.value.trim() })}
              />
              <span className="text-muted-foreground block text-xs">{accounts.find((account) => account.number === value)?.label}</span>
            </>
          );
        }}
      />
    </div>
  );
}
