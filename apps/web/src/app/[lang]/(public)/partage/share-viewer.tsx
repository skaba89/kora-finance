"use client";

import { useEffect, useRef, useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { type ConsultResult, consultFundingShareAction } from "@/lib/actions/funding";
import { FUNDING_KIND_LABELS, formatBytes, shareTokenFromHash } from "@/lib/funding";

type State = { phase: "loading" } | { phase: "missing" } | { phase: "done"; token: string; result: ConsultResult };

function formatDay(iso: string, english: boolean) {
  return new Intl.DateTimeFormat(english ? "en-GB" : "fr-FR", { dateStyle: "long", timeZone: "UTC" }).format(new Date(iso));
}

/**
 * Lit le jeton dans le fragment (jamais transmis au serveur dans l'URL), puis le
 * transmet dans le corps d'une Server Action. Les téléchargements passent par un
 * formulaire POST : le jeton reste hors des URL et des en-têtes Referer.
 */
export function ShareViewer({ english }: { english: boolean }) {
  const [state, setState] = useState<State>({ phase: "loading" });
  const started = useRef(false);
  const tr = (fr: string, en: string) => (english ? en : fr);

  useEffect(() => {
    // Une seule consultation journalisée par ouverture de page.
    if (started.current) return;
    started.current = true;
    const token = shareTokenFromHash(window.location.hash);
    const failed: ConsultResult = { ok: false, message: english ? "The pack could not be loaded. Try again later." : "Le dossier n'a pas pu être chargé. Réessayez plus tard." };
    const next: Promise<State> = token
      ? consultFundingShareAction(token, english).catch(() => failed).then(result => ({ phase: "done", token, result }))
      : Promise.resolve({ phase: "missing" });
    void next.then(setState);
  }, [english]);

  if (state.phase === "loading") {
    return <div role="status" aria-live="polite" className="bg-muted h-40 animate-pulse rounded" aria-label={tr("Chargement du dossier…", "Loading the pack…")} />;
  }
  if (state.phase === "missing") {
    return (
      <Alert role="alert">
        <AlertDescription>{tr("Ce lien est incomplet. Ouvrez le lien complet reçu de l'entreprise.", "This link is incomplete. Open the full link you received from the company.")}</AlertDescription>
      </Alert>
    );
  }
  if (!state.result.ok) {
    return (
      <Alert variant="destructive" role="alert">
        <AlertDescription>{state.result.message}</AlertDescription>
      </Alert>
    );
  }
  const { pack } = state.result;
  return (
    <div className="flex flex-col gap-4">
      <dl className="grid gap-2 text-sm">
        <div><dt className="text-muted-foreground">{tr("Entreprise", "Company")}</dt><dd className="font-medium wrap-anywhere">{pack.company_name}</dd></div>
        <div><dt className="text-muted-foreground">{tr("Destinataire", "Recipient")}</dt><dd className="wrap-anywhere">{pack.recipient}</dd></div>
        <div><dt className="text-muted-foreground">{tr("Période", "Period")}</dt><dd>{formatDay(pack.date_from, english)} — {formatDay(pack.date_to, english)} ({pack.currency})</dd></div>
        <div><dt className="text-muted-foreground">{tr("Généré le", "Generated on")}</dt><dd>{formatDay(pack.generated_at, english)}</dd></div>
        <div><dt className="text-muted-foreground">{tr("Lien valable jusqu'au", "Link valid until")}</dt><dd>{formatDay(pack.expires_at, english)}</dd></div>
      </dl>
      <ul className="flex flex-col gap-2" aria-label={tr("Documents du dossier", "Pack documents")}>
        {pack.documents.map(document => (
          <li key={document.kind}>
            <form method="post" action="/partage/telecharger" className="flex items-center justify-between gap-2 rounded-lg border p-2">
              <input type="hidden" name="token" value={state.token} />
              <input type="hidden" name="kind" value={document.kind} />
              <span className="text-sm">
                {FUNDING_KIND_LABELS[document.kind][english ? 1 : 0]}
                <span className="text-muted-foreground block text-xs">{formatBytes(document.size_bytes, english ? "en" : "fr")}</span>
              </span>
              <Button type="submit" variant="outline" size="sm">{tr("Télécharger", "Download")}</Button>
            </form>
          </li>
        ))}
      </ul>
      <p className="text-muted-foreground text-xs">
        {tr(
          "Documents figés à la date de génération, établis à partir de la comptabilité de l'entreprise ; ils n'ont pas été audités par Kora. Chaque consultation est communiquée à l'entreprise.",
          "Documents frozen at generation time, produced from the company's accounting records; they have not been audited by Kora. Each viewing is reported to the company.",
        )}
      </p>
    </div>
  );
}
