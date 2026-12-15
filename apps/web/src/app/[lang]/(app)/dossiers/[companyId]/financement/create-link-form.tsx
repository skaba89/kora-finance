"use client";

import { useState } from "react";

import { ActionForm } from "@/components/forms/action-form";
import { Button } from "@/components/ui/button";
import type { ActionState } from "@/lib/actions/state";
import { LINK_DAYS, shareUrl } from "@/lib/funding";

type Props = {
  action: (state: ActionState, formData: FormData) => Promise<ActionState>;
  english: boolean;
};

function CreatedLink({ token, english }: { token: string; english: boolean }) {
  const [copied, setCopied] = useState(false);
  const url = shareUrl(window.location.origin, token);
  const tr = (fr: string, en: string) => (english ? en : fr);
  return (
    <div className="rounded-lg border border-amber-400/70 bg-amber-50 p-3 text-sm text-amber-950 dark:bg-amber-950/40 dark:text-amber-100" data-funding-link>
      <p className="font-medium">{tr("Lien à transmettre au destinataire (affiché une seule fois)", "Link to send to the recipient (shown only once)")}</p>
      <label className="mt-2 grid gap-1">
        <span className="sr-only">{tr("Lien de consultation", "Viewing link")}</span>
        <input readOnly value={url} onFocus={event => event.currentTarget.select()} className="bg-background min-h-11 w-full rounded-lg border px-3 font-mono text-xs" />
      </label>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <Button type="button" variant="outline" size="sm" onClick={() => {
          navigator.clipboard?.writeText(url).then(() => setCopied(true), () => setCopied(false));
        }}>{tr("Copier le lien", "Copy link")}</Button>
        {copied && <span role="status">{tr("Copié.", "Copied.")}</span>}
      </div>
      <p className="mt-2 text-xs">{tr("Transmettez-le par un canal sûr : toute personne qui détient ce lien peut consulter le dossier jusqu'à son expiration ou sa révocation.", "Send it through a secure channel: anyone holding this link can view the pack until it expires or is revoked.")}</p>
    </div>
  );
}

/** Création d'un lien : le jeton renvoyé n'est affiché qu'ici, une seule fois. */
export function CreateLinkForm({ action, english }: Props) {
  const tr = (fr: string, en: string) => (english ? en : fr);
  return (
    <ActionForm
      action={action}
      submitLabel={tr("Créer le lien", "Create link")}
      pendingLabel={tr("Création…", "Creating…")}
      renderResult={state => {
        const token = state.status === "success" ? state.data?.token : undefined;
        return typeof token === "string" ? <CreatedLink token={token} english={english} /> : null;
      }}
    >
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="grid gap-1 text-sm">
          {tr("Destinataire (banque, IMF…)", "Recipient (bank, MFI…)")}
          <input name="recipient" required maxLength={200} className="bg-background min-h-11 rounded-lg border px-3" />
        </label>
        <label className="grid gap-1 text-sm">
          {tr("Validité (jours)", "Valid for (days)")}
          <input name="expires_in_days" type="number" inputMode="numeric" min={LINK_DAYS.min} max={LINK_DAYS.max} required defaultValue={LINK_DAYS.default} className="bg-background min-h-11 rounded-lg border px-3" />
        </label>
      </div>
    </ActionForm>
  );
}
