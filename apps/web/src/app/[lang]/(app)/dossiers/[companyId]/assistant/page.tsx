import type { Metadata } from "next";

import { AiDocBox } from "@/components/ai/ai-doc-box";
import { ReadingAutoRefresh } from "@/components/attachments/reading-auto-refresh";
import { ActionForm } from "@/components/forms/action-form";
import { PageHeader } from "@/components/page-header";
import { Label } from "@/components/ui/label";
import { updateAiAutomationAction } from "@/lib/actions/ai-automation";
import { askAiQuestionAction } from "@/lib/actions/ai-questions";
import type { components } from "@/lib/api/schema";
import { can, getAiAutomation, getAiDocQuestions, getAiEngine, getAiQuestions, getCompany, getModuleCapabilities } from "@/lib/dal";
import { formatDate, formatDateTime, formatMoney } from "@/lib/format";
import { interpolate } from "@/lib/i18n/interpolate";
import { getDictionary } from "@/lib/i18n/server";

type Question = components["schemas"]["QuestionOut"];

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getDictionary();
  return { title: t.aiQuestions.title };
}

/** Questions en langage naturel (7D) : l'IA choisit un indicateur, Kora calcule. */
export default async function AiQuestionsPage({ params }: PageProps<"/[lang]/dossiers/[companyId]/assistant">) {
  const { companyId } = await params;
  const [{ t, locale }, company, capabilities] = await Promise.all([
    getDictionary(),
    getCompany(companyId),
    getModuleCapabilities(companyId),
  ]);
  const q = t.aiQuestions;
  const enabled = capabilities.some((row) => row.module === "ai" && row.configured_status === "enabled");
  if (!enabled) {
    return (
      <>
        <PageHeader title={q.title} />
        <p className="text-muted-foreground text-sm" role="status">{q.disabled}</p>
      </>
    );
  }
  // Questions sur les pièces (A09) : lecture des écritures et de leurs pièces exigée.
  const readsPieces = can(company, "entries:read");
  const [history, automation, engine, docQuestions] = await Promise.all([
    getAiQuestions(companyId), getAiAutomation(companyId), getAiEngine(),
    readsPieces ? getAiDocQuestions(companyId) : Promise.resolve([]),
  ]);
  const au = t.aiAutomation;
  const editable = can(company, "company:update");
  const triggers = [
    ["draft_from_attachment", au.draft, au.draftHint, automation.draft_from_attachment],
    ["categorize_statements", au.categorize, au.categorizeHint, automation.categorize_statements],
    ["weekly_review", au.weekly, au.weeklyHint, automation.weekly_review],
    ["reminder_drafts", au.reminders, au.remindersHint, automation.reminder_drafts],
  ] as const;
  const currency = company.company.currency;
  const money = (value: string) => formatMoney(BigInt(value), currency, locale);

  const answerBlock = (item: Question) => {
    const answer = item.answer;
    if (!answer) return null;
    const metric = interpolate(q.metrics[answer.metric], { prefix: answer.account_prefix ?? "" });
    const period = answer.date_from
      ? interpolate(q.periodFrom, { from: formatDate(answer.date_from, locale), to: formatDate(answer.date_to, locale) })
      : interpolate(q.periodAt, { date: formatDate(answer.date_to, locale) });
    return (
      <div className="space-y-2">
        <p className="text-base">
          <span className="font-medium">{metric}</span> {period} :{" "}
          <span className="font-semibold tabular-nums">{money(answer.value)}</span>
        </p>
        {answer.debit !== null && answer.credit !== null ? (
          <p className="text-muted-foreground text-sm tabular-nums">
            {q.debit} {money(answer.debit)} · {q.credit} {money(answer.credit)}
          </p>
        ) : null}
        {answer.details.length > 0 ? (
          <div className="text-sm">
            <p className="text-muted-foreground">{q.details}</p>
            <ul className="mt-1 space-y-0.5">
              {answer.details.map((d) => (
                <li key={d.number} className="flex justify-between gap-4">
                  <span>
                    <span className="font-mono text-xs">{d.number}</span> {d.label}
                  </span>
                  <span className="tabular-nums">{money(d.amount)}</span>
                </li>
              ))}
            </ul>
            {answer.accounts_count > answer.details.length ? (
              <p className="text-muted-foreground mt-1 text-xs">
                {interpolate(q.moreAccounts, { n: String(answer.accounts_count) })}
              </p>
            ) : null}
          </div>
        ) : null}
        {answer.checks.map((check) => (
          <p key={check} className="text-warning text-xs">{q.checks[check] ?? check}</p>
        ))}
        {item.completed_at ? (
          <p className="text-muted-foreground text-xs">
            {interpolate(q.computed, { date: formatDateTime(item.completed_at, locale) })}
          </p>
        ) : null}
      </div>
    );
  };

  return (
    <>
      <PageHeader title={q.title} subtitle={q.subtitle} />
      <p className="mb-4 rounded-lg border bg-info/5 p-3 text-info text-sm">
        {interpolate(q.notice, { engine: t.aiEngine[engine] })} {q.expert}
      </p>
      {readsPieces ? <AiDocBox companyId={companyId} engine={engine} questions={docQuestions} t={t} /> : null}
      <section aria-labelledby="automatismes-titre" className="mb-6 flex max-w-2xl flex-col gap-3 rounded-xl border bg-card p-4 sm:p-6">
        <h2 id="automatismes-titre" className="font-medium">
          {au.title}
        </h2>
        <p className="text-muted-foreground text-sm">{au.intro}</p>
        {automation.availability.claude_service ? null : <p className="text-warning text-sm">{au.claudeOff}</p>}
        {automation.availability.reading_service ? null : <p className="text-warning text-sm">{au.readingOff}</p>}
        {editable ? (
          <ActionForm
            action={updateAiAutomationAction.bind(null, companyId)}
            submitLabel={au.save}
            pendingLabel={t.common.pending}
            variant="outline"
          >
            <input type="hidden" name="revision" value={automation.revision} />
            {triggers.map(([name, label, hint, checked]) => (
              <label key={name} className="flex min-h-11 items-start gap-3 text-sm">
                <input type="checkbox" name={name} defaultChecked={checked} className="mt-1 size-4" />
                <span>
                  <span className="font-medium">{label}</span>
                  <span className="text-muted-foreground block">{hint}</span>
                </span>
              </label>
            ))}
          </ActionForm>
        ) : (
          <>
            <ul className="flex flex-col gap-1 text-sm">
              {triggers.map(([name, label, , checked]) => (
                <li key={name}>
                  {checked ? "✓" : "—"} {label}
                </li>
              ))}
            </ul>
            <p className="text-muted-foreground text-xs">{au.readOnly}</p>
          </>
        )}
      </section>

      <ActionForm
        action={askAiQuestionAction.bind(null, companyId)}
        submitLabel={q.submit}
        pendingLabel={t.common.pending}
        resetOnSuccess
        className="mb-6 max-w-2xl"
      >
        <div className="flex flex-col gap-2">
          <Label htmlFor="ai-question">{q.label}</Label>
          <textarea
            id="ai-question"
            name="question"
            required
            maxLength={500}
            rows={2}
            placeholder={q.placeholder}
            className="border-input bg-background focus-visible:ring-ring/50 rounded-md border px-3 py-2 text-sm outline-none focus-visible:ring-3"
          />
        </div>
      </ActionForm>

      {history.some((item) => item.status === "pending") ? <ReadingAutoRefresh /> : null}
      <h2 className="mb-2 font-medium">{q.history}</h2>
      {history.length === 0 ? (
        <p className="rounded-xl border border-dashed p-6 text-center text-muted-foreground text-sm" role="status">
          {q.none}
        </p>
      ) : (
        <ol className="space-y-3">
          {history.map((item) => (
            <li key={item.id} className="space-y-2 rounded-lg border p-4">
              <p className="font-medium">« {item.question} »</p>
              {item.understood_as ? (
                <p className="text-muted-foreground text-xs">{interpolate(q.understood, { text: item.understood_as })}</p>
              ) : null}
              {item.status === "pending" ? (
                <p role="status" className="text-sm">
                  {q.pending}
                </p>
              ) : null}
              {item.status === "expired" ? <p role="status" className="text-sm">{q.expired}</p> : null}
              {item.status === "failed" ? (
                <p role="status" className="text-sm">
                  {q.errors[item.error_code ?? ""] ?? interpolate(q.failed, { code: item.error_code ?? "" })}
                </p>
              ) : null}
              {answerBlock(item)}
            </li>
          ))}
        </ol>
      )}
    </>
  );
}
