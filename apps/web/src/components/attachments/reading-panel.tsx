import { InlineAction } from "@/components/forms/inline-action";
import { requestAttachmentReadingAction } from "@/lib/actions/attachments";
import { api } from "@/lib/api/server";
import { formatConfidence, readingSuggestionsView } from "@/lib/reading-display";

import { ProposalPanel } from "./proposal-panel";
import { ReadingAutoRefresh } from "./reading-auto-refresh";

function Chips({ values, empty }: { values: string[]; empty: string }) {
  if (values.length === 0) return <span className="text-muted-foreground">{empty}</span>;
  return (
    <ul className="flex flex-wrap gap-1.5">
      {values.map((value, index) => (
        <li key={`${index}-${value}`} className="bg-background rounded-md border px-2 py-0.5 font-medium tabular-nums">
          {value}
        </li>
      ))}
    </ul>
  );
}

export async function ReadingPanel({ companyId, attachmentId, canWrite, posted = false, english }: {
  companyId: string;
  attachmentId: string;
  canWrite: boolean;
  posted?: boolean;
  english: boolean;
}) {
  const tr = (fr: string, en: string) => english ? en : fr;
  const locale = english ? "en" : "fr";
  const { data, response } = await (await api()).GET(
    "/api/v1/companies/{company_id}/attachments/{attachment_id}/reading",
    { params: { path: { company_id: companyId, attachment_id: attachmentId } } },
  );
  if (!response.ok && response.status !== 404) {
    return <p className="text-muted-foreground text-xs">{tr("Lecture indisponible.", "Reading unavailable.")}</p>;
  }
  const view = readingSuggestionsView(data?.suggestions, locale);
  return (
    <section className="bg-muted/30 w-full min-w-0 space-y-2 rounded-md border p-3 text-sm">
      <p className="font-medium">{tr("Lecture assistée du document", "Assisted document reading")}</p>
      <p className="text-muted-foreground text-xs">
        {tr("Suggestions à vérifier sur la pièce originale. Aucune écriture n'est modifiée.", "Verify suggestions against the original document. No entry is modified.")}
      </p>
      {data?.status === "pending" && (
        <p role="status">
          {tr("Lecture en cours… le résultat s'affiche automatiquement.", "Reading in progress… the result will appear automatically.")}
          <ReadingAutoRefresh />
        </p>
      )}
      {data?.status === "failed" && <p role="status">{tr("La lecture a échoué.", "Reading failed.")}</p>}
      {data?.status === "succeeded" && (
        <div className="space-y-2">
          <dl className="grid gap-x-4 gap-y-2 sm:grid-cols-[max-content_1fr] sm:items-baseline">
            {data.confidence_pct != null && (
              <>
                <dt className="text-muted-foreground">{tr("Confiance OCR", "OCR confidence")}</dt>
                <dd className="font-medium tabular-nums">{formatConfidence(data.confidence_pct, locale)}</dd>
              </>
            )}
            <dt className="text-muted-foreground">{tr("Dates suggérées", "Suggested dates")}</dt>
            <dd><Chips values={view.dates} empty="—" /></dd>
            <dt className="text-muted-foreground">{tr("Montants suggérés", "Suggested amounts")}</dt>
            <dd><Chips values={view.amounts} empty="—" /></dd>
            <dt className="text-muted-foreground">{tr("Comptes suggérés (SYSCOHADA)", "Suggested accounts (SYSCOHADA)")}</dt>
            <dd><Chips values={view.accounts} empty="—" /></dd>
          </dl>
          <p className="text-muted-foreground text-xs">
            {tr(
              "Comptes à vérifier — non appliqués. Heuristique indicative, à valider par un expert-comptable.",
              "Accounts to verify — not applied. Indicative heuristic; validate with a chartered accountant.",
            )}
          </p>
          {data.text_truncated && <p>{tr("Texte tronqué.", "Text truncated.")}</p>}
          {data.text && <details><summary>{tr("Texte reconnu", "Recognized text")}</summary><pre className="mt-2 max-h-64 overflow-auto whitespace-pre-wrap wrap-anywhere text-xs">{data.text}</pre></details>}
          <ProposalPanel companyId={companyId} attachmentId={attachmentId} canWrite={canWrite} posted={posted} english={english} />
        </div>
      )}
      {canWrite && (!data || data.status === "failed") && (
        <InlineAction
          action={requestAttachmentReadingAction.bind(null, companyId, attachmentId, english)}
          label={data?.status === "failed" ? tr("Réessayer", "Retry") : tr("Lire la pièce", "Read document")}
          pendingLabel={tr("Demande en cours…", "Requesting…")}
          confirm={tr("Envoyer cette pièce au service de lecture DSIG ?", "Send this document to the DSIG reading service?")}
          showSuccess
        />
      )}
    </section>
  );
}
