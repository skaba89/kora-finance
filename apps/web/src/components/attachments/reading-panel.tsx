import { InlineAction } from "@/components/forms/inline-action";
import { requestAttachmentReadingAction } from "@/lib/actions/attachments";
import { api } from "@/lib/api/server";

export async function ReadingPanel({ companyId, attachmentId, canWrite, english }: {
  companyId: string;
  attachmentId: string;
  canWrite: boolean;
  english: boolean;
}) {
  const tr = (fr: string, en: string) => english ? en : fr;
  const { data, response } = await (await api()).GET(
    "/api/v1/companies/{company_id}/attachments/{attachment_id}/reading",
    { params: { path: { company_id: companyId, attachment_id: attachmentId } } },
  );
  if (!response.ok && response.status !== 404) {
    return <p className="text-muted-foreground text-xs">{tr("Lecture indisponible.", "Reading unavailable.")}</p>;
  }
  return (
    <section className="bg-muted/30 w-full min-w-0 space-y-2 rounded-md border p-3 text-sm">
      <p className="font-medium">{tr("Lecture assistée du document", "Assisted document reading")}</p>
      <p className="text-muted-foreground text-xs">
        {tr("Suggestions à vérifier sur la pièce originale. Aucune écriture n'est modifiée.", "Verify suggestions against the original document. No entry is modified.")}
      </p>
      {data?.status === "pending" && <p role="status">{tr("Lecture en cours. Actualisez la page pour consulter le résultat.", "Reading in progress. Refresh the page to see the result.")}</p>}
      {data?.status === "failed" && <p role="status">{tr("La lecture a échoué.", "Reading failed.")}</p>}
      {data?.status === "succeeded" && (
        <div className="space-y-2">
          {data.confidence_pct != null && <p>{tr("Confiance OCR", "OCR confidence")}: {data.confidence_pct}%</p>}
          <p className="wrap-anywhere">{tr("Dates suggérées", "Suggested dates")}: {data.suggestions?.dates.join(", ") || "—"}</p>
          <p className="wrap-anywhere">{tr("Montants suggérés (GNF)", "Suggested amounts (GNF)")}: {data.suggestions?.amounts.join(", ") || "—"}</p>
          <p className="wrap-anywhere">
            {tr("Comptes suggérés (SYSCOHADA)", "Suggested accounts (SYSCOHADA)")}:{" "}
            {data.suggestions?.accounts?.join(", ") || "—"}
          </p>
          <p className="text-muted-foreground text-xs">
            {tr(
              "Comptes à vérifier — non appliqués. Heuristique indicative, à valider par un expert-comptable.",
              "Accounts to verify — not applied. Indicative heuristic; validate with a chartered accountant.",
            )}
          </p>
          {data.text_truncated && <p>{tr("Texte tronqué.", "Text truncated.")}</p>}
          {data.text && <details><summary>{tr("Texte reconnu", "Recognized text")}</summary><pre className="mt-2 max-h-64 overflow-auto whitespace-pre-wrap wrap-anywhere text-xs">{data.text}</pre></details>}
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
