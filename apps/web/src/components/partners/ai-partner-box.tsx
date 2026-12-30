import Link from "next/link";

import { ReadingAutoRefresh } from "@/components/attachments/reading-auto-refresh";
import { ActionForm } from "@/components/forms/action-form";
import { Label } from "@/components/ui/label";
import { createAiPartnerDraftAction } from "@/lib/actions/ai-partners";
import type { AiEngine } from "@/lib/ai-engine";
import type { components } from "@/lib/api/schema";
import { interpolate } from "@/lib/i18n/interpolate";
import type { Dictionary } from "@/lib/i18n/server";
import { partnerPrefillHref } from "@/lib/partner-prefill";

type Draft = components["schemas"]["PartnerDraftOut"];
type Result = components["schemas"]["PartnerDraftResult"];

const FIELDS = ["contact_name", "phone", "email", "address", "tax_id", "rccm"] as const;

/**
 * Fiche tiers depuis un texte collé (7I) : signature d'e-mail, en-tête de facture,
 * carte de visite → formulaire « Nouveau tier » pré-rempli. L'IA ne fait que recopier
 * des coordonnées contrôlées par Kora ; la personne vérifie et enregistre elle-même.
 */
export function AiPartnerBox({
  companyId,
  moduleOn,
  engine,
  drafts,
  t,
}: {
  companyId: string;
  moduleOn: boolean;
  engine: AiEngine;
  drafts: Draft[];
  t: Dictionary;
}) {
  const g = t.aiPartners;
  const base = `/dossiers/${companyId}/tiers`;
  if (!moduleOn || engine === "disabled") {
    return (
      <section aria-labelledby="ia-tiers-titre" className="mb-6 max-w-2xl rounded-xl border border-dashed p-4">
        <h2 id="ia-tiers-titre" className="font-medium">
          {g.title}
        </h2>
        <p className="text-muted-foreground mt-1 text-sm" role="status">
          {moduleOn ? g.engineOff : g.moduleOff}
        </p>
      </section>
    );
  }

  const kind = (result: Result) =>
    result.is_client && result.is_supplier
      ? t.partners.kinds.both
      : result.is_client
        ? t.partners.kinds.client
        : result.is_supplier
          ? t.partners.kinds.supplier
          : g.kindToChoose;

  const summary = (draft: Draft) => {
    const result = draft.result;
    if (!result) return null;
    return (
      <div className="space-y-1 text-sm">
        <p className="font-medium">
          {result.name ?? <span className="text-muted-foreground">{g.nameToFill}</span>} · {kind(result)}
        </p>
        <ul className="space-y-0.5">
          {FIELDS.filter((key) => result[key]).map((key) => (
            <li key={key}>
              {g.fields[key]} : {result[key]}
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
        {result.duplicates.length > 0 ? (
          <p className="text-warning text-xs">
            {interpolate(g.duplicates, { names: result.duplicates.map((d) => d.name).join(", ") })}
          </p>
        ) : null}
        <p>
          <Link href={partnerPrefillHref(base, draft.id)} className="font-medium underline underline-offset-4">
            {g.open}
          </Link>
        </p>
      </div>
    );
  };

  return (
    <section aria-labelledby="ia-tiers-titre" className="mb-8 flex max-w-2xl flex-col gap-3 rounded-xl border bg-card p-4 sm:p-6">
      <h2 id="ia-tiers-titre" className="font-medium">
        {g.title}
      </h2>
      <p className="text-muted-foreground text-sm">{interpolate(g.intro, { engine: t.aiEngine[engine] })}</p>
      <p className="text-warning text-sm font-medium" role="note">
        {g.warning}
      </p>
      <ActionForm
        action={createAiPartnerDraftAction.bind(null, companyId)}
        submitLabel={g.submit}
        pendingLabel={t.common.pending}
        resetOnSuccess
      >
        <div className="flex flex-col gap-2">
          <Label htmlFor="ia-tiers-texte">{g.label}</Label>
          <textarea
            id="ia-tiers-texte"
            name="text"
            required
            maxLength={1000}
            rows={4}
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
              <p className="line-clamp-3 text-sm">« {draft.text} »</p>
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
