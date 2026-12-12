"use client";

import { useId, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import type { Locale } from "@/lib/i18n/config";

import {
  buildBillingReminderMailto,
  buildBillingReminderSubject,
  buildBillingReminderText,
  type BillingReminderFields,
} from "./reminder-text";

type Props = Omit<BillingReminderFields, "locale"> & {
  locale: Locale;
};

/**
 * Préparation manuelle d'une relance SaaS : texte généré, copie presse-papiers,
 * lien mailto optionnel. Aucun envoi SMTP, aucun prélèvement (D5).
 */
export function PrepareBillingReminder(props: Props) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const textRef = useRef<HTMLTextAreaElement>(null);
  const [copyState, setCopyState] = useState<"idle" | "copied" | "failed">("idle");
  const copied = copyState === "copied";
  const fields: BillingReminderFields = props;
  const text = buildBillingReminderText(fields);
  const subject = buildBillingReminderSubject(fields);
  const mailto = buildBillingReminderMailto(fields);
  const en = props.locale === "en";

  function open() {
    setCopyState("idle");
    dialogRef.current?.showModal();
  }

  function close() {
    dialogRef.current?.close();
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setCopyState("copied");
    } catch {
      // Presse-papiers refusé ou absent (contexte non HTTPS) : le dire et
      // sélectionner le texte pour une copie manuelle.
      setCopyState("failed");
      textRef.current?.focus();
      textRef.current?.select();
    }
  }

  return (
    <>
      <Button type="button" variant="outline" size="sm" onClick={open}>
        {en ? "Prepare a reminder" : "Préparer une relance"}
      </Button>
      <dialog
        ref={dialogRef}
        aria-labelledby={titleId}
        className="bg-background text-foreground fixed inset-0 m-auto max-h-[min(90vh,40rem)] w-[min(100%-2rem,36rem)] rounded-lg border p-0 shadow-lg open:flex open:flex-col"
        onClose={() => setCopyState("idle")}
      >
        <div className="flex items-start justify-between gap-3 border-b px-4 py-3">
          <h2 id={titleId} className="text-base font-semibold">
            {en ? "Prepare a reminder" : "Préparer une relance"}
          </h2>
          <Button type="button" variant="ghost" size="sm" onClick={close} aria-label={en ? "Close" : "Fermer"}>
            {en ? "Close" : "Fermer"}
          </Button>
        </div>
        <div className="grid gap-3 overflow-y-auto px-4 py-3 text-sm">
          <p className="text-muted-foreground">
            {en
              ? "Copy this text or open your mail client. No automatic email is sent; no online payment."
              : "Copiez ce texte ou ouvrez votre client mail. Aucun email automatique n'est envoyé ; aucun paiement en ligne."}
          </p>
          <p>
            <span className="text-muted-foreground">{en ? "Subject" : "Objet"} : </span>
            <span className="font-medium">{subject}</span>
          </p>
          <label className="grid gap-1.5">
            <span className="font-medium">{en ? "Reminder text" : "Texte de relance"}</span>
            <textarea
              ref={textRef}
              readOnly
              rows={14}
              className="min-h-48 w-full rounded-md border bg-muted/40 px-3 py-2 font-mono text-xs leading-relaxed"
              value={text}
              aria-label={en ? "Reminder text" : "Texte de relance"}
            />
          </label>
          {copyState === "failed" ? (
            <p role="alert" className="text-destructive">
              {en
                ? "Automatic copy unavailable. The text is selected: copy it with Ctrl+C (or ⌘C)."
                : "Copie automatique indisponible. Le texte est sélectionné : copiez-le avec Ctrl+C (ou ⌘C)."}
            </p>
          ) : null}
          <div className="flex flex-wrap gap-2">
            <Button type="button" size="sm" onClick={copy}>
              {copied
                ? en
                  ? "Copied"
                  : "Copié"
                : en
                  ? "Copy text"
                  : "Copier le texte"}
            </Button>
            <Button type="button" variant="outline" size="sm" asChild>
              <a href={mailto}>{en ? "Open mail client" : "Ouvrir le client mail"}</a>
            </Button>
          </div>
        </div>
      </dialog>
    </>
  );
}
