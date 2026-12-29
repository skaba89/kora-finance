import Link from "next/link";

import { ReadingAutoRefresh } from "@/components/attachments/reading-auto-refresh";
import { ActionForm } from "@/components/forms/action-form";
import { Label } from "@/components/ui/label";
import { createAiGuidedDraftAction } from "@/lib/actions/ai-guided";
import type { AiEngine } from "@/lib/ai-engine";
import type { components } from "@/lib/api/schema";
import { formatDate, formatMoney } from "@/lib/format";
import { prefillHref } from "@/lib/guided-prefill";
import type { Locale } from "@/lib/i18n/config";
import { interpolate } from "@/lib/i18n/interpolate";
import type { Dictionary } from "@/lib/i18n/server";

type Draft = components["schemas"]["GuidedDraftOut"];

/**
 * Saisie en langage naturel (7G) : une phrase → formulaire guidé pré-rempli. L'IA ne
 * fait que proposer des choix contrôlés par Kora ; la personne vérifie et enregistre
 * elle-même par le formulaire habituel (aperçu puis brouillon).
 */
export function AiGuidedBox({
  companyId,
  base,
  moduleOn,
  engine,
  drafts,
  currency,
  locale,
  t,
}: {
  companyId: string;
  base: string;
  moduleOn: boolean;
  engine: AiEngine;
  drafts: Draft[];
  currency: string;
  locale: Locale;
  t: Dictionary;
}) {
  const g = t.aiGuided;
  if (!moduleOn || engine === "disabled") {
    return (
      <section aria-labelledby="ia-saisie-titre" className="mb-6 max-w-2xl rounded-xl border border-dashed p-4">
        <h2 id="ia-saisie-titre" className="font-medium">
          {g.title}
        </h2>
        <p className="text-muted-foreground mt-1 text-sm" role="status">
          {moduleOn ? g.engineOff : g.moduleOff}
        </p>
      </section>
    );
  }

  const summary = (draft: Draft) => {
    const result = draft.result;
    if (!result) return null;
    const accounts = (["nature", "treasury", "target_treasury", "party"] as const).filter((key) => result.accounts[key]);
    return (
      <div className="space-y-1 text-sm">
        <p className="font-medium">{t.guided.operations[result.operation].title}</p>
        <ul className="space-y-0.5">
          <li>
            {g.amount} :{" "}
            {result.amount ? (
              <span className="tabular-nums">{formatMoney(BigInt(result.amount), currency, locale)}</span>
            ) : (
              <span className="text-muted-foreground">{g.toFill}</span>
            )}
          </li>
          <li>
            {g.date} :{" "}
            {result.entry_date ? formatDate(result.entry_date, locale) : <span className="text-muted-foreground">{g.toFill}</span>}
          </li>
          {accounts.map((key) => (
            <li key={key}>
              {g.accounts[key]} : {result.accounts[key]}
            </li>
          ))}
          {result.vat_included ? <li>{g.vat}</li> : null}
        </ul>
        {result.understood_as ? (
          <p className="text-muted-foreground text-xs">{interpolate(g.understood, { text: result.understood_as })}</p>
        ) : null}
        {result.checks.map((check) => (
          <p key={check} className="text-warning text-xs">
            {g.checks[check] ?? check}
          </p>
        ))}
        <p>
          <Link href={prefillHref(base, result)} className="font-medium underline underline-offset-4">
            {g.open}
          </Link>
        </p>
      </div>
    );
  };

  return (
    <section aria-labelledby="ia-saisie-titre" className="mb-8 flex max-w-2xl flex-col gap-3 rounded-xl border bg-card p-4 sm:p-6">
      <h2 id="ia-saisie-titre" className="font-medium">
        {g.title}
      </h2>
      <p className="text-muted-foreground text-sm">{interpolate(g.intro, { engine: t.aiEngine[engine] })}</p>
      <p className="text-warning text-sm font-medium" role="note">
        {g.warning}
      </p>
      <ActionForm
        action={createAiGuidedDraftAction.bind(null, companyId)}
        submitLabel={g.submit}
        pendingLabel={t.common.pending}
        resetOnSuccess
      >
        <div className="flex flex-col gap-2">
          <Label htmlFor="ia-saisie-phrase">{g.label}</Label>
          <textarea
            id="ia-saisie-phrase"
            name="text"
            required
            maxLength={500}
            rows={2}
            placeholder={g.placeholder}
            className="border-input bg-background focus-visible:ring-ring/50 rounded-md border px-3 py-2 text-sm outline-none focus-visible:ring-3"
          />
        </div>
      </ActionForm>

      {drafts.some((draft) => draft.status === "pending") ? <ReadingAutoRefresh /> : null}
      <h3 className="mt-2 text-sm font-medium">{g.history}</h3>
      {drafts.length === 0 ? (
        <p className="text-muted-foreground text-sm" role="status">
          {g.none}
        </p>
      ) : (
        <ol className="space-y-3">
          {drafts.map((draft) => (
            <li key={draft.id} className="space-y-2 rounded-lg border p-3">
              <p className="text-sm">« {draft.text} »</p>
              {draft.status === "pending" ? (
                <p role="status" className="text-sm">
                  {g.pending}
                </p>
              ) : null}
              {draft.status === "expired" ? (
                <p role="status" className="text-sm">
                  {g.expired}
                </p>
              ) : null}
              {draft.status === "failed" ? (
                <p role="status" className="text-sm">
                  {g.errors[draft.error_code ?? ""] ?? interpolate(g.failed, { code: draft.error_code ?? "" })}
                </p>
              ) : null}
              {summary(draft)}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
