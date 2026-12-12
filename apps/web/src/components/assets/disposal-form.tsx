"use client";

import { startTransition, useActionState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { ActionState } from "@/lib/actions/state";
import { formatMoney } from "@/lib/format";
import type { Locale } from "@/lib/i18n/config";

const IDLE: ActionState = { status: "idle" };

type Proposal = {
  disposed_on: string;
  kind: string;
  proceeds: string;
  completed_periods: number;
  accumulated_depreciation: string;
  carrying_amount: string;
  result_amount: string;
  posting_disabled: boolean;
  recorded: boolean;
  warnings: string[];
  lines: {
    role: string;
    label: string;
    suggested_accounts: string[];
    debit: string;
    credit: string;
    note: string;
  }[];
};

type Labels = {
  title: string;
  date: string;
  proceeds: string;
  periods: string;
  periodsHint: string;
  kind: string;
  kindCurrent: string;
  kindHao: string;
  note: string;
  preview: string;
  record: string;
  pending: string;
  previewTitle: string;
  role: string;
  accounts: string;
  debit: string;
  credit: string;
  carrying: string;
  result: string;
  accumulated: string;
  neverPosted: string;
};

/**
 * Proposition de cession : aperçu puis trace d'audit.
 * Aucune écriture n'est créée ni validée.
 */
export function DisposalForm({
  action,
  labels,
  currency,
  locale,
  maxPeriods,
  defaultDate,
}: {
  action: (state: ActionState, formData: FormData) => Promise<ActionState>;
  labels: Labels;
  currency: string;
  locale: Locale;
  maxPeriods: number;
  defaultDate: string;
}) {
  const [state, formAction, pending] = useActionState(action, IDLE);
  const proposal =
    state.status === "success" ? (state.data?.proposal as Proposal | undefined) : undefined;
  const money = (value: string) => formatMoney(BigInt(value), currency, locale);

  return (
    <form
      action={formAction}
      className="flex flex-col gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        const submitter = (event.nativeEvent as SubmitEvent).submitter;
        const data = new FormData(event.currentTarget, submitter);
        startTransition(() => formAction(data));
      }}
    >
      <h2 className="font-semibold">{labels.title}</h2>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="disposal-date">{labels.date}</Label>
          <Input id="disposal-date" name="disposed_on" type="date" defaultValue={defaultDate} required />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="disposal-proceeds">{labels.proceeds}</Label>
          <Input id="disposal-proceeds" name="proceeds" inputMode="numeric" required defaultValue="0" />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="disposal-periods">{labels.periods}</Label>
          <Input
            id="disposal-periods"
            name="completed_periods"
            type="number"
            min={0}
            max={maxPeriods}
            required
            defaultValue={0}
          />
          <p className="text-muted-foreground text-xs">{labels.periodsHint}</p>
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="disposal-kind">{labels.kind}</Label>
          <select
            id="disposal-kind"
            name="kind"
            defaultValue="current"
            className="border-input bg-background h-9 rounded-md border px-3 text-sm"
          >
            <option value="current">{labels.kindCurrent}</option>
            <option value="hao">{labels.kindHao}</option>
          </select>
        </div>
        <div className="flex flex-col gap-1.5 sm:col-span-2">
          <Label htmlFor="disposal-note">{labels.note}</Label>
          <Input id="disposal-note" name="note" maxLength={500} />
        </div>
      </div>

      {state.status === "error" && state.message ? (
        <Alert variant="destructive" role="alert">
          <AlertDescription>
            <p>{state.message}</p>
          </AlertDescription>
        </Alert>
      ) : null}

      {state.status === "success" && state.message ? (
        <Alert role="status">
          <AlertDescription>{state.message}</AlertDescription>
        </Alert>
      ) : null}

      {proposal ? (
        <section aria-labelledby="disposal-preview-title" className="rounded-xl border p-4">
          <h3 id="disposal-preview-title" className="mb-2 font-medium">
            {labels.previewTitle}
          </h3>
          <dl className="mb-3 grid gap-2 sm:grid-cols-3 text-sm">
            <div>
              <dt className="text-muted-foreground">{labels.accumulated}</dt>
              <dd className="font-semibold tabular-nums">{money(proposal.accumulated_depreciation)}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">{labels.carrying}</dt>
              <dd className="font-semibold tabular-nums">{money(proposal.carrying_amount)}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">{labels.result}</dt>
              <dd className="font-semibold tabular-nums">
                {formatMoney(BigInt(proposal.result_amount), currency, locale)}
              </dd>
            </div>
          </dl>
          <p className="text-muted-foreground mb-2 text-xs" role="note">
            {labels.neverPosted}
            {proposal.recorded ? " · audit" : ""}
          </p>
          {proposal.warnings.map((warning) => (
            <p key={warning} role="note" className="mb-1 text-sm text-amber-800 dark:text-amber-400">
              {warning}
            </p>
          ))}
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>{labels.role}</TableHead>
                <TableHead>{labels.accounts}</TableHead>
                <TableHead className="text-right">{labels.debit}</TableHead>
                <TableHead className="text-right">{labels.credit}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {proposal.lines.map((line) => (
                <TableRow key={line.role}>
                  <TableCell className="whitespace-normal">
                    <span className="font-medium">{line.label}</span>
                    <p className="text-muted-foreground text-xs">{line.note}</p>
                  </TableCell>
                  <TableCell className="font-mono text-xs">{line.suggested_accounts.join(", ")}</TableCell>
                  <TableCell className="text-right tabular-nums">
                    {line.debit === "0" ? "" : money(line.debit)}
                  </TableCell>
                  <TableCell className="text-right tabular-nums">
                    {line.credit === "0" ? "" : money(line.credit)}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </section>
      ) : null}

      <div className="flex flex-wrap gap-3">
        <Button type="submit" name="intent" value="preview" variant="outline" disabled={pending}>
          {labels.preview}
        </Button>
        <Button type="submit" name="intent" value="record" disabled={pending}>
          {pending ? labels.pending : labels.record}
        </Button>
      </div>
    </form>
  );
}
