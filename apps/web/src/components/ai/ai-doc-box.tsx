import Link from "next/link";

import { ReadingAutoRefresh } from "@/components/attachments/reading-auto-refresh";
import { ActionForm } from "@/components/forms/action-form";
import { Label } from "@/components/ui/label";
import { askAiDocQuestionAction } from "@/lib/actions/ai-docs";
import type { AiEngine } from "@/lib/ai-engine";
import type { components } from "@/lib/api/schema";
import { interpolate } from "@/lib/i18n/interpolate";
import type { Dictionary } from "@/lib/i18n/server";

type Question = components["schemas"]["DocQuestionOut"];

/**
 * Question sur les pièces du dossier (A09) : Kora cherche les passages dans le texte
 * reconnu des pièces, l'IA répond en les citant, Kora contrôle citations et chiffres.
 * Chaque citation renvoie à la pièce et à son écriture. Lecture seule.
 */
export function AiDocBox({
  companyId,
  engine,
  questions,
  t,
}: {
  companyId: string;
  engine: AiEngine;
  questions: Question[];
  t: Dictionary;
}) {
  const g = t.aiDocs;
  const base = `/dossiers/${companyId}`;
  if (engine === "disabled") {
    return (
      <section aria-labelledby="ia-pieces-titre" className="mb-6 max-w-2xl rounded-xl border border-dashed p-4">
        <h2 id="ia-pieces-titre" className="font-medium">
          {g.title}
        </h2>
        <p className="text-muted-foreground mt-1 text-sm" role="status">
          {g.engineOff}
        </p>
      </section>
    );
  }

  const answer = (item: Question) => {
    const result = item.result;
    if (!result) return null;
    return (
      <div className="space-y-2 text-sm">
        {result.answer ? <p className="text-base">{result.answer}</p> : null}
        {result.checks.map((check) => (
          <p key={check} className={result.answer ? "text-warning text-xs" : "text-sm"}>
            {g.checks[check] ?? check}
          </p>
        ))}
        {result.citations.length > 0 ? (
          <div>
            <p className="text-muted-foreground text-xs">{g.sources}</p>
            <ul className="mt-1 space-y-2">
              {result.citations.map((c) => (
                <li key={c.ref} className="rounded-md border bg-muted/30 p-2">
                  <p className="text-xs">
                    <a href={`${base}/pieces/${c.attachment_id}`} className="font-medium underline underline-offset-4">
                      {c.filename}
                    </a>
                    {" · "}
                    <Link href={`${base}/ecritures/${c.entry_id}`} className="underline underline-offset-4">
                      {g.openEntry}
                    </Link>
                  </p>
                  <blockquote className="text-muted-foreground mt-1 text-xs italic">{c.excerpt}</blockquote>
                </li>
              ))}
            </ul>
          </div>
        ) : null}
      </div>
    );
  };

  return (
    <section aria-labelledby="ia-pieces-titre" className="mb-8 flex max-w-2xl flex-col gap-3 rounded-xl border bg-card p-4 sm:p-6">
      <h2 id="ia-pieces-titre" className="font-medium">
        {g.title}
      </h2>
      <p className="text-muted-foreground text-sm">{interpolate(g.intro, { engine: t.aiEngine[engine] })}</p>
      <p className="text-muted-foreground text-xs">{g.readOnly}</p>
      <p className="text-warning text-sm font-medium" role="note">
        {g.warning}
      </p>
      <ActionForm
        action={askAiDocQuestionAction.bind(null, companyId)}
        submitLabel={g.submit}
        pendingLabel={t.common.pending}
        resetOnSuccess
      >
        <div className="flex flex-col gap-2">
          <Label htmlFor="ia-pieces-question">{g.label}</Label>
          <input
            id="ia-pieces-question"
            name="question"
            required
            maxLength={500}
            placeholder={g.placeholder}
            className="border-input bg-background focus-visible:ring-ring/50 h-9 rounded-md border px-3 text-sm outline-none focus-visible:ring-3"
          />
        </div>
      </ActionForm>

      {questions.some((q) => q.status === "pending") ? <ReadingAutoRefresh /> : null}
      <h3 className="mt-2 text-sm font-medium">{g.history}</h3>
      {questions.length === 0 ? (
        <p className="text-muted-foreground text-sm" role="status">
          {g.none}
        </p>
      ) : (
        <ol className="space-y-3">
          {questions.map((item) => (
            <li key={item.id} className="space-y-2 rounded-lg border p-3">
              <p className="text-sm font-medium">« {item.question} »</p>
              {item.status === "pending" ? (
                <p role="status" className="text-sm">
                  {g.pending}
                </p>
              ) : null}
              {item.status === "expired" ? (
                <p role="status" className="text-sm">
                  {g.expired}
                </p>
              ) : null}
              {item.status === "failed" ? (
                <p role="status" className="text-sm">
                  {g.errors[item.error_code ?? ""] ?? interpolate(g.failed, { code: item.error_code ?? "" })}
                </p>
              ) : null}
              {answer(item)}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
