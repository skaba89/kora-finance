import Link from "next/link";

import { ReadingAutoRefresh } from "@/components/attachments/reading-auto-refresh";
import { ActionForm } from "@/components/forms/action-form";
import { Label } from "@/components/ui/label";
import { applyAiSalesDraftAction, createAiSalesDraftAction } from "@/lib/actions/ai-sales";
import type { AiEngine } from "@/lib/ai-engine";
import type { components } from "@/lib/api/schema";
import { formatDate, formatMoney } from "@/lib/format";
import type { Locale } from "@/lib/i18n/config";
import { interpolate } from "@/lib/i18n/interpolate";
import type { Dictionary } from "@/lib/i18n/server";
import { quantityInput } from "@/lib/sales-prefill";

type Draft = components["schemas"]["SalesDraftOut"];
type Result = components["schemas"]["SalesDraftResult"];

/**
 * Facture ou devis depuis une phrase (7H). L'IA propose un brouillon contrôlé par
 * Kora ; la personne vérifie puis crée le brouillon (jamais émis, numéroté ni envoyé),
 * ou le complète dans le formulaire de création pré-rempli s'il manque une valeur.
 */
export function AiSalesBox({
  companyId,
  moduleOn,
  engine,
  drafts,
  currency,
  locale,
  t,
}: {
  companyId: string;
  moduleOn: boolean;
  engine: AiEngine;
  drafts: Draft[];
  currency: string;
  locale: Locale;
  t: Dictionary;
}) {
  const g = t.aiSales;
  const base = `/dossiers/${companyId}/ventes`;
  if (!moduleOn || engine === "disabled") {
    return (
      <section aria-labelledby="ia-vente-titre" className="mb-6 max-w-2xl rounded-xl border border-dashed p-4">
        <h2 id="ia-vente-titre" className="font-medium">
          {g.title}
        </h2>
        <p className="text-muted-foreground mt-1 text-sm" role="status">
          {moduleOn ? g.engineOff : g.moduleOff}
        </p>
      </section>
    );
  }

  const toFill = <span className="text-muted-foreground">{g.toFill}</span>;
  const quantity = (value: number | null) => {
    const raw = quantityInput(value);
    return raw ? (locale === "fr" ? raw.replace(".", ",") : raw) : toFill;
  };

  const summary = (draft: Draft, result: Result) => (
    <div className="space-y-2 text-sm">
      <p className="font-medium">{result.doc_kind ? g.kinds[result.doc_kind] : g.kindToChoose}</p>
      <p>
        {g.client} : {result.partner_name ?? toFill}
      </p>
      {result.due_on ? (
        <p>
          {g.due} : {formatDate(result.due_on, locale)}
        </p>
      ) : null}
      {result.lines.length === 0 ? <p className="text-muted-foreground">{g.noLine}</p> : null}
      <ul className="space-y-1">
        {result.lines.map((line, index) => (
          <li key={index} className="rounded-md border px-2 py-1">
            <span className="font-medium">{line.label ?? toFill}</span> — {g.lineQty} {quantity(line.quantity)} ×{" "}
            {line.unit_price_ht ? (
              <span className="tabular-nums">{formatMoney(BigInt(line.unit_price_ht), currency, locale)}</span>
            ) : (
              toFill
            )}{" "}
            — {g.lineTax} : {line.tax_label ?? toFill}
            {line.checks.map((check) => (
              <span key={check} className="text-warning block text-xs">
                {g.checks[check] ?? check}
              </span>
            ))}
          </li>
        ))}
      </ul>
      {result.understood_as ? (
        <p className="text-muted-foreground text-xs">{interpolate(g.understood, { text: result.understood_as })}</p>
      ) : null}
      {result.checks.map((check) => (
        <p key={check} className="text-warning text-xs">
          {g.checks[check] ?? check}
        </p>
      ))}
      {draft.applied_at ? (
        <p role="status">
          {g.applied}{" "}
          <Link href={base} className="font-medium underline underline-offset-4">
            {g.openList}
          </Link>
        </p>
      ) : result.complete ? (
        <div className="space-y-1">
          <p className="text-muted-foreground text-xs">{g.draftOnly}</p>
          <ActionForm
            action={applyAiSalesDraftAction.bind(null, companyId, draft.id)}
            submitLabel={g.create}
            pendingLabel={t.common.pending}
          />
        </div>
      ) : (
        <p>
          <span className="text-muted-foreground block text-xs">{g.incomplete}</span>
          <Link
            href={`${base}?${new URLSearchParams({ vue: "nouveau", proposition: draft.id })}`}
            className="font-medium underline underline-offset-4"
          >
            {g.complete}
          </Link>
        </p>
      )}
    </div>
  );

  return (
    <section aria-labelledby="ia-vente-titre" className="mb-8 flex max-w-2xl flex-col gap-3 rounded-xl border bg-card p-4 sm:p-6">
      <h2 id="ia-vente-titre" className="font-medium">
        {g.title}
      </h2>
      <p className="text-muted-foreground text-sm">{interpolate(g.intro, { engine: t.aiEngine[engine] })}</p>
      <p className="text-warning text-sm font-medium" role="note">
        {g.warning}
      </p>
      <ActionForm
        action={createAiSalesDraftAction.bind(null, companyId)}
        submitLabel={g.submit}
        pendingLabel={t.common.pending}
        resetOnSuccess
      >
        <div className="flex flex-col gap-2">
          <Label htmlFor="ia-vente-phrase">{g.label}</Label>
          <textarea
            id="ia-vente-phrase"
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
              {draft.result ? summary(draft, draft.result) : null}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
