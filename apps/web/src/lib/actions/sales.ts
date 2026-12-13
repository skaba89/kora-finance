"use server";

import { refresh } from "next/cache";

import { api } from "@/lib/api/server";
import { actionDictionary, failure, field } from "@/lib/actions/support";
import type { ActionState } from "./state";
import { integerAmountInput } from "@/lib/amounts";

type LineBody = {
  label: string;
  quantity: number;
  unit_price_ht: number;
  discount_bp: number;
  tax_rate_id?: string;
  tax_exempt_reason?: string;
};

/** Lit jusqu'à trois lignes du formulaire de création (quantités en unités,
 * converties en millièmes pour l'API : jamais de flottant). */
function parseLines(formData: FormData): LineBody[] {
  const lines: LineBody[] = [];
  for (let slot = 1; slot <= 3; slot += 1) {
    const label = field(formData, `label_${slot}`);
    if (!label) continue;
    const units = Number(field(formData, `qty_${slot}`) || "0");
    const price = Number(field(formData, `price_${slot}`) || "0");
    if (!Number.isFinite(units) || units <= 0 || !Number.isFinite(price) || price < 0) continue;
    const discountPercent = Number(field(formData, `discount_${slot}`) || "0");
    const line: LineBody = {
      label,
      quantity: Math.round(units * 1000),
      unit_price_ht: Math.round(price),
      discount_bp: Math.max(0, Math.min(10000, Math.round(discountPercent * 100))),
    };
    const mode = field(formData, `tax_mode_${slot}`);
    if (mode === "rate") {
      const rate = field(formData, `tax_rate_${slot}`);
      if (rate) line.tax_rate_id = rate;
      else line.tax_exempt_reason = "Taux manquant : à compléter";
    } else {
      line.tax_exempt_reason = field(formData, `tax_reason_${slot}`) || "Exonéré";
    }
    lines.push(line);
  }
  return lines;
}

/** Crée un brouillon (devis, facture ou avoir) : jamais numéroté à la création. */
export async function createDocumentAction(
  companyId: string,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const kind = field(formData, "doc_kind");
  if (kind !== "quote" && kind !== "invoice" && kind !== "credit_note") {
    return { status: "error", message: "Type de document inconnu." };
  }
  const lines = parseLines(formData);
  if (lines.length === 0) {
    const t = await actionDictionary();
    return { status: "error", message: t.sales.lineRequired };
  }
  const partnerId = field(formData, "partner_id");
  const { error, response } = await (await api()).POST(
    "/api/v1/companies/{company_id}/sales",
    {
      params: { path: { company_id: companyId } },
      body: {
        doc_kind: kind,
        partner_id: partnerId,
        lines,
        due_on: field(formData, "due_on") || undefined,
        valid_until: field(formData, "valid_until") || undefined,
        notes: field(formData, "notes") || undefined,
        origin_document_id: field(formData, "origin_document_id") || undefined,
        reverses_document_id: field(formData, "reverses_document_id") || undefined,
      },
    },
  );
  if (!response.ok) return failure(error);
  const t = await actionDictionary();
  refresh();
  return { status: "success", message: t.common.saved };
}

/** Émission définitive d'une facture ou d'un avoir : numérotation sans trou. */
export async function issueDocumentAction(
  companyId: string,
  documentId: string,
  _: ActionState,
): Promise<ActionState> {
  const { error, response } = await (await api()).POST(
    "/api/v1/companies/{company_id}/sales/{document_id}/issue",
    { params: { path: { company_id: companyId, document_id: documentId } } },
  );
  if (!response.ok) return failure(error);
  const t = await actionDictionary();
  refresh();
  return { status: "success", message: t.sales.issued };
}

/** Envoi d'un devis : numérotation définitive à l'envoi. */
export async function sendQuoteAction(
  companyId: string,
  documentId: string,
  _: ActionState,
): Promise<ActionState> {
  const { error, response } = await (await api()).POST(
    "/api/v1/companies/{company_id}/sales/{document_id}/send",
    { params: { path: { company_id: companyId, document_id: documentId } } },
  );
  if (!response.ok) return failure(error);
  const t = await actionDictionary();
  refresh();
  return { status: "success", message: t.sales.sent };
}

/** Acceptation ou refus d'un devis envoyé (le numéro est conservé). */
export async function decideQuoteAction(
  companyId: string,
  documentId: string,
  accepted: boolean,
  _: ActionState,
): Promise<ActionState> {
  const { error, response } = await (await api()).POST(
    "/api/v1/companies/{company_id}/sales/{document_id}/decision",
    {
      params: { path: { company_id: companyId, document_id: documentId } },
      body: { accepted },
    },
  );
  if (!response.ok) return failure(error);
  const t = await actionDictionary();
  refresh();
  return { status: "success", message: t.common.saved };
}

/** Conversion d'un devis accepté en facture brouillon (numérotée à son émission). */
export async function convertQuoteAction(
  companyId: string,
  documentId: string,
  _: ActionState,
): Promise<ActionState> {
  const { error, response } = await (await api()).POST(
    "/api/v1/companies/{company_id}/sales/{document_id}/convert",
    { params: { path: { company_id: companyId, document_id: documentId } } },
  );
  if (!response.ok) return failure(error);
  const t = await actionDictionary();
  refresh();
  return { status: "success", message: t.sales.converted };
}

/** Annulation d'une facture émise (numéro conservé, jamais réutilisé). */
export async function cancelInvoiceAction(
  companyId: string,
  documentId: string,
  _: ActionState,
): Promise<ActionState> {
  const { error, response } = await (await api()).POST(
    "/api/v1/companies/{company_id}/sales/{document_id}/cancel",
    { params: { path: { company_id: companyId, document_id: documentId } } },
  );
  if (!response.ok) return failure(error);
  const t = await actionDictionary();
  refresh();
  return { status: "success", message: t.sales.cancelled };
}

/** Suppression d'un brouillon : aucun numéro n'a été consommé (pas de trou). */
export async function deleteDocumentAction(
  companyId: string,
  documentId: string,
  _: ActionState,
): Promise<ActionState> {
  const { error, response } = await (await api()).DELETE(
    "/api/v1/companies/{company_id}/sales/{document_id}",
    { params: { path: { company_id: companyId, document_id: documentId } } },
  );
  if (!response.ok) return failure(error);
  const t = await actionDictionary();
  refresh();
  return { status: "success", message: t.sales.deleted };
}

/** Enregistre un règlement client sur une facture émise (lettrage commercial 4C).
 * Le montant est contrôlé côté serveur : jamais au-delà du solde restant dû. */
export async function createPaymentAction(
  companyId: string,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const documentId = field(formData, "document_id");
  const amount = integerAmountInput(field(formData, "amount"));
  const method = field(formData, "method") || "CASH";
  if (!documentId || !Number.isFinite(amount) || amount <= 0) {
    const t = await actionDictionary();
    return { status: "error", message: t.sales.paymentAmountRequired };
  }
  const { error, response } = await (await api()).POST(
    "/api/v1/companies/{company_id}/payments",
    {
      params: { path: { company_id: companyId } },
      body: {
        paid_on: field(formData, "paid_on") || new Date().toISOString().slice(0, 10),
        method: method as
          | "CASH"
          | "BANK_TRANSFER"
          | "MOBILE_MONEY"
          | "CHECK"
          | "CARD"
          | "OTHER",
        allocations: [{ document_id: documentId, amount: amount }],
        reference: field(formData, "reference") || undefined,
        notes: field(formData, "notes") || undefined,
      },
    },
  );
  if (!response.ok) return failure(error);
  const t = await actionDictionary();
  refresh();
  return { status: "success", message: t.sales.paymentRecorded };
}

/** Supprime un règlement (correction de saisie) : les soldes sont libérés. */
export async function deletePaymentAction(
  companyId: string,
  paymentId: string,
  _: ActionState,
): Promise<ActionState> {
  const { error, response } = await (await api()).DELETE(
    "/api/v1/companies/{company_id}/payments/{payment_id}",
    { params: { path: { company_id: companyId, payment_id: paymentId } } },
  );
  if (!response.ok) return failure(error);
  const t = await actionDictionary();
  refresh();
  return { status: "success", message: t.sales.paymentDeleted };
}

/** Enregistre une relance d'une facture échue (Phase 4D) : le niveau est compté
 * par l'API sous verrou (jamais saisi), une seule relance par facture et par
 * jour ; l'email part depuis le worker — une panne de la file ne bloque pas la
 * relance (renvoi possible depuis l'historique). */
export async function createReminderAction(
  companyId: string,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const documentId = field(formData, "document_id");
  if (!documentId) {
    const t = await actionDictionary();
    return { status: "error", message: t.sales.reminderDocRequired };
  }
  const { error, response } = await (await api()).POST(
    "/api/v1/companies/{company_id}/reminders",
    {
      params: { path: { company_id: companyId } },
      body: {
        document_id: documentId,
        reminded_on: new Date().toISOString().slice(0, 10),
        note: field(formData, "note") || undefined,
      },
    },
  );
  if (!response.ok) return failure(error);
  const t = await actionDictionary();
  refresh();
  return { status: "success", message: t.sales.reminderCreated };
}

/** Re-programme l'envoi email d'une relance déjà enregistrée : la relance reste
 * inchangée (immuable), l'action est journalisée. */
export async function resendReminderAction(
  companyId: string,
  reminderId: string,
  _: ActionState,
): Promise<ActionState> {
  const { error, response } = await (await api()).POST(
    "/api/v1/companies/{company_id}/reminders/{reminder_id}/resend",
    { params: { path: { company_id: companyId, reminder_id: reminderId } } },
  );
  if (!response.ok) return failure(error);
  const t = await actionDictionary();
  refresh();
  return { status: "success", message: t.sales.reminderResent };
}

/** Enregistre la politique de relance automatique du dossier (Phase B, lot 2) :
 * upsert audité — activation et échéancier d'escalade (jours de retard, ex.
 * « 1, 7, 15 »). L'exécution est périodique côté worker : une relance par
 * facture et par jour, aucune écriture comptable. */
export async function updateReminderPolicyAction(
  companyId: string,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const t = await actionDictionary();
  const offsetsBruts = field(formData, "offsets_days");
  if (!offsetsBruts) {
    return { status: "error", message: t.sales.autoOffsetsRequired };
  }
  const offsets = offsetsBruts
    .split(",")
    .map((valeur) => Number.parseInt(valeur.trim(), 10))
    .filter((valeur) => Number.isInteger(valeur));
  if (offsets.length === 0) {
    return { status: "error", message: t.sales.autoOffsetsRequired };
  }
  const { error, response } = await (await api()).PUT(
    "/api/v1/companies/{company_id}/reminders/policy",
    {
      params: { path: { company_id: companyId } },
      body: {
        enabled: field(formData, "enabled") === "on",
        offsets_days: offsets,
      },
    },
  );
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: t.sales.autoSaved };
}

/** Comptabilise une facture ou un avoir émis (Phase 4E) : acte explicite du
 * comptable — crée et valide l'écriture du journal des ventes, liée au document.
 * Refusé si le document est déjà comptabilisé (409) ; une erreur se corrige par
 * contre-passation au grand livre. */
export async function postDocumentEntryAction(
  companyId: string,
  documentId: string,
  _: ActionState,
): Promise<ActionState> {
  const { error, response } = await (await api()).POST(
    "/api/v1/companies/{company_id}/sales/{document_id}/entry",
    { params: { path: { company_id: companyId, document_id: documentId } }, body: {} },
  );
  if (!response.ok) return failure(error);
  const t = await actionDictionary();
  refresh();
  return { status: "success", message: t.sales.posted };
}

/** Comptabilise un règlement (Phase 4E) : crée et valide l'écriture du journal
 * de trésorerie (caisse, banque ou Mobile Money selon le mode), liée au
 * règlement. Refusé si le règlement est déjà comptabilisé (409). */
export async function postPaymentEntryAction(
  companyId: string,
  paymentId: string,
  _: ActionState,
): Promise<ActionState> {
  const { error, response } = await (await api()).POST(
    "/api/v1/companies/{company_id}/payments/{payment_id}/entry",
    { params: { path: { company_id: companyId, payment_id: paymentId } }, body: {} },
  );
  if (!response.ok) return failure(error);
  const t = await actionDictionary();
  refresh();
  return { status: "success", message: t.sales.paymentPosted };
}

/** Envoie un document numéroté par email avec son PDF en pièce jointe (4D-bis) :
 * l'adresse explicite prime sur l'email de la fiche du tier ; le PDF est rendu
 * depuis les instantanés figés à l'émission et l'email part depuis le worker —
 * une panne de la file n'annule pas l'enregistrement (renvoi possible). */
export async function sendDocumentEmailAction(
  companyId: string,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const documentId = field(formData, "document_id");
  if (!documentId) {
    const t = await actionDictionary();
    return { status: "error", message: t.sales.emailDocRequired };
  }
  const to = field(formData, "to");
  const { error, response } = await (await api()).POST(
    "/api/v1/companies/{company_id}/sales/{document_id}/email",
    {
      params: { path: { company_id: companyId, document_id: documentId } },
      body: {
        to: to || undefined,
        note: field(formData, "note") || undefined,
      },
    },
  );
  if (!response.ok) return failure(error);
  const t = await actionDictionary();
  refresh();
  return { status: "success", message: t.sales.emailQueued };
}

/** Crée un acompte client (lot B-3) : argent reçu sans facture visée. Le
 * montant reste non affecté jusqu'à l'affectation ultérieure ou au
 * remboursement — jamais comptabilisé comme un encaissement lettré. */
export async function createDepositAction(
  companyId: string,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const t = await actionDictionary();
  const partnerId = field(formData, "partner_id");
  const amount = integerAmountInput(field(formData, "amount"));
  if (!partnerId || !Number.isFinite(amount) || amount <= 0) {
    return { status: "error", message: t.sales.acompteAmountRequired };
  }
  const { error, response } = await (await api()).POST(
    "/api/v1/companies/{company_id}/payments",
    {
      params: { path: { company_id: companyId } },
      body: {
        paid_on: field(formData, "paid_on") || new Date().toISOString().slice(0, 10),
        method: (field(formData, "method") || "CASH") as
          | "CASH"
          | "BANK_TRANSFER"
          | "MOBILE_MONEY"
          | "CHECK"
          | "CARD"
          | "OTHER",
        allocations: [],
        amount: amount,
        partner_id: partnerId,
        reference: field(formData, "reference") || undefined,
        notes: field(formData, "notes") || undefined,
      },
    },
  );
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: t.sales.acompteRecorded };
}

/** Affecte ultérieurement le reste non affecté d'un règlement (acompte ou
 * trop-perçu) à une facture émise du même tier (lot B-3). La cible est
 * **absolue** : répéter la même demande ne change rien (idempotence), la
 * hausse seule est permise, jamais au-delà du disponible ni du solde. */
export async function allocatePaymentAction(
  companyId: string,
  paymentId: string,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const t = await actionDictionary();
  const documentId = field(formData, "document_id");
  const target = integerAmountInput(field(formData, "target"));
  if (!documentId || !Number.isFinite(target) || target <= 0) {
    return { status: "error", message: t.sales.allocationTargetRequired };
  }
  const { error, response } = await (await api()).POST(
    "/api/v1/companies/{company_id}/payments/{payment_id}/allocations",
    {
      params: { path: { company_id: companyId, payment_id: paymentId } },
      body: { allocations: [{ document_id: documentId, amount: target }] },
    },
  );
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: t.sales.allocationsAdded };
}

/** Rembourse au client une part du reste non affecté d'un règlement (lot B-3) :
 * jamais au-delà du disponible contrôlé sous verrou (montant - affectations -
 * remboursements déjà saisis). */
export async function refundPaymentAction(
  companyId: string,
  paymentId: string,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const t = await actionDictionary();
  const amount = integerAmountInput(field(formData, "amount"));
  if (!Number.isFinite(amount) || amount <= 0) {
    return { status: "error", message: t.sales.refundAmountRequired };
  }
  const { error, response } = await (await api()).POST(
    "/api/v1/companies/{company_id}/payments/{payment_id}/refund",
    {
      params: { path: { company_id: companyId, payment_id: paymentId } },
      body: {
        refunded_on: field(formData, "refunded_on") || new Date().toISOString().slice(0, 10),
        method: (field(formData, "method") || "CASH") as
          | "CASH"
          | "BANK_TRANSFER"
          | "MOBILE_MONEY"
          | "CHECK"
          | "CARD"
          | "OTHER",
        amount: amount,
        reference: field(formData, "reference") || undefined,
        notes: field(formData, "notes") || undefined,
      },
    },
  );
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: t.sales.refundRecorded };
}

/** Supprime un remboursement (correction de saisie) : le disponible du
 * règlement porteur est restitué, l'action est journalisée. */
export async function deleteRefundAction(
  companyId: string,
  refundId: string,
  _: ActionState,
): Promise<ActionState> {
  const { error, response } = await (await api()).DELETE(
    "/api/v1/companies/{company_id}/payment-refunds/{refund_id}",
    { params: { path: { company_id: companyId, refund_id: refundId } } },
  );
  if (!response.ok) return failure(error);
  const t = await actionDictionary();
  refresh();
  return { status: "success", message: t.sales.refundDeleted };
}

/** Transfert d'acompte (lot B-3) : couvre en comptabilité les affectations
 * ajoutées après la comptabilisation du règlement — débit 4191, crédit du
 * compte de tiers, au journal des opérations diverses. */
export async function postAllocationEntryAction(
  companyId: string,
  paymentId: string,
  _: ActionState,
): Promise<ActionState> {
  const { error, response } = await (await api()).POST(
    "/api/v1/companies/{company_id}/payments/{payment_id}/allocation-entry",
    { params: { path: { company_id: companyId, payment_id: paymentId } } },
  );
  if (!response.ok) return failure(error);
  const t = await actionDictionary();
  refresh();
  return { status: "success", message: t.sales.allocationEntryPosted };
}

/** Comptabilise un remboursement (lot B-3) : débit du 4191 « Clients, avances
 * et acomptes reçus », crédit de la trésorerie. Exige un règlement porteur
 * comptabilisé (écriture vivante). */
export async function postRefundEntryAction(
  companyId: string,
  refundId: string,
  _: ActionState,
): Promise<ActionState> {
  const { error, response } = await (await api()).POST(
    "/api/v1/companies/{company_id}/payment-refunds/{refund_id}/entry",
    { params: { path: { company_id: companyId, refund_id: refundId } }, body: {} },
  );
  if (!response.ok) return failure(error);
  const t = await actionDictionary();
  refresh();
  return { status: "success", message: t.sales.refundEntryPosted };
}


/** Remplace l'échéancier d'une facture émise (lot B-4) : tranches renumérotées
 * 1..N, sémantique PUT idempotente. Jusqu'à trois tranches au formulaire ; le
 * service refuse une somme supérieure au solde restant dû. */
export async function updateScheduleAction(
  companyId: string,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const t = await actionDictionary();
  const documentId = field(formData, "document_id");
  if (!documentId) {
    return { status: "error", message: t.sales.scheduleDocRequired };
  }
  const lines: { expected_on: string; expected_amount: number; note?: string }[] = [];
  for (const slot of [1, 2, 3]) {
    const day = field(formData, `expected_on_${slot}`);
    const rawAmount = field(formData, `expected_amount_${slot}`);
    if (!day && rawAmount.trim() === "") continue;
    const montant = integerAmountInput(rawAmount);
    if (!day || !Number.isFinite(montant) || montant <= 0) {
      return { status: "error", message: t.sales.scheduleLineIncomplete };
    }
    const note = field(formData, `note_${slot}`);
    lines.push({
      expected_on: day,
      expected_amount: montant,
      ...(note ? { note } : {}),
    });
  }
  if (lines.length === 0) {
    return { status: "error", message: t.sales.scheduleLinesRequired };
  }
  const { error, response } = await (await api()).PUT(
    "/api/v1/companies/{company_id}/sales/{document_id}/schedule",
    {
      params: { path: { company_id: companyId, document_id: documentId } },
      body: { lines },
    },
  );
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: t.sales.scheduleSaved };
}
