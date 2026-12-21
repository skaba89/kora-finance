/**
 * Texte de relance SaaS (préparation manuelle) — aucun envoi SMTP.
 * Montants en chaînes d'unités mineures, formatés via formatMoney (pas de flottant).
 */

import { formatDate, formatMoney } from "@/lib/format";
import type { Locale } from "@/lib/i18n/config";

export type BillingReminderFields = {
  companyName: string;
  invoiceNumber: string;
  /** Date d'échéance ISO (AAAA-MM-JJ). */
  dueDate: string;
  /** Reste dû en unités mineures (chaîne de chiffres). */
  remaining: string;
  currency: string;
  locale: Locale;
};

/** Objet du message de relance (FR/EN). */
export function buildBillingReminderSubject(fields: BillingReminderFields): string {
  const { invoiceNumber, companyName, locale } = fields;
  return locale === "en"
    ? `Reminder — invoice ${invoiceNumber} (${companyName})`
    : `Relance — facture ${invoiceNumber} (${companyName})`;
}

/**
 * Corps de relance prêt à copier / coller dans un client mail.
 * Destinataire = nom du dossier ; reste dû formaté sans arithmétique flottante.
 */
export function buildBillingReminderText(fields: BillingReminderFields): string {
  const remainingLabel = formatMoney(BigInt(fields.remaining), fields.currency, fields.locale);
  const due = formatDate(fields.dueDate, fields.locale);
  if (fields.locale === "en") {
    return [
      `Dear ${fields.companyName},`,
      "",
      `We remind you that invoice ${fields.invoiceNumber} for company dossier « ${fields.companyName} »,`,
      `due on ${due}, still has an outstanding balance of ${remainingLabel}.`,
      "",
      "Please arrange payment at your earliest convenience.",
      "",
      "This message was prepared in Kora Finance for manual sending — no automatic email was sent.",
      "",
      "Kind regards,",
      "DSIG — Kora Finance subscriptions",
    ].join("\n");
  }
  return [
    `Bonjour ${fields.companyName},`,
    "",
    `Nous vous rappelons que la facture ${fields.invoiceNumber} concernant le dossier « ${fields.companyName} »,`,
    `échue le ${due}, reste due pour un montant de ${remainingLabel}.`,
    "",
    "Merci de procéder au règlement dans les meilleurs délais.",
    "",
    "Ce texte a été préparé dans Kora Finance pour un envoi manuel — aucun email automatique n'a été envoyé.",
    "",
    "Cordialement,",
    "DSIG — Abonnements Kora Finance",
  ].join("\n");
}

/** Lien mailto sans destinataire prérempli (adresse absente de la facture plateforme). */
export function buildBillingReminderMailto(fields: BillingReminderFields): string {
  const subject = buildBillingReminderSubject(fields);
  const body = buildBillingReminderText(fields);
  return `mailto:?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
}
