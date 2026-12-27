import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { fr } from "@/lib/i18n/fr";
import { form, IDLE, stubApi } from "@/test/server-actions";

// Langue de la session réglable par test : les messages de contrôle existent en FR et EN.
const session = vi.hoisted(() => ({ locale: "fr" }));
vi.mock("next/headers", () => ({
  cookies: async () => ({
    get: (name: string) =>
      name === "kora_at"
        ? { name, value: "jeton-essai" }
        : name === "kora_locale"
          ? { name, value: session.locale }
          : undefined,
  }),
  headers: async () => new Headers(),
}));
vi.mock("next/cache", () => ({ refresh: vi.fn(), revalidatePath: vi.fn() }));

const billing = await import("./billing");
const COMPANY = "0b6c3f2e-8f4a-4c1e-9d2b-5a7e1c3d9f00";
const base = "/api/v1/platform/billing/invoices";
const invoice = {
  company_id: COMPANY,
  label: "Abonnement Essentiel 2027",
  period_start: "2027-01-01",
  period_months: "12",
  issue_date: "2027-01-02",
  due_date: "2027-01-31",
  amount_ht: "1 200 000",
  vat_rate: "18",
};

beforeEach(() => {
  session.locale = "fr";
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("facture d'abonnement (C02-A, sans paiement en ligne)", () => {
  it.each([
    [{ company_id: "c1" }, "Dossier, libellé et dates sont requis."],
    [{ label: "" }, "Dossier, libellé et dates sont requis."],
    [{ due_date: "31/01/2027" }, "Dossier, libellé et dates sont requis."],
    [{ period_months: "0" }, "Durée entre 1 et 36 mois."],
    [{ period_months: "37" }, "Durée entre 1 et 36 mois."],
    [{ period_months: "douze" }, "Durée entre 1 et 36 mois."],
    [{ amount_ht: "0" }, "Montant HT invalide."],
    [{ amount_ht: "12,5" }, "Montant HT invalide."],
    [{ vat_rate: "18 %" }, "Taux de TVA invalide (ex. 0 ou 18)."],
  ])("saisie invalide %j refusée sans appel", async (change, message) => {
    const sent = stubApi();
    expect(await billing.createSubscriptionInvoiceAction(IDLE, form({ ...invoice, ...change }))).toEqual({
      status: "error",
      message,
    });
    expect(sent).toEqual([]);
  });

  it("message de contrôle en anglais si la session est en anglais", async () => {
    session.locale = "en";
    stubApi();
    expect(await billing.createSubscriptionInvoiceAction(IDLE, form({ ...invoice, period_months: "40" }))).toEqual({
      status: "error",
      message: "Duration between 1 and 36 months.",
    });
  });

  it("corps émis : montant entier en chaîne, TVA en points de base", async () => {
    const sent = stubApi(() => ({ status: 201, body: {} }));
    expect(await billing.createSubscriptionInvoiceAction(IDLE, form(invoice))).toEqual({
      status: "success",
      message: fr.common.saved,
    });
    expect(sent[0]).toEqual({
      method: "POST",
      path: base,
      body: {
        company_id: COMPANY,
        label: "Abonnement Essentiel 2027",
        period_start: "2027-01-01",
        period_months: 12,
        issue_date: "2027-01-02",
        due_date: "2027-01-31",
        amount_ht: "1200000",
        vat_rate_bp: 1800,
      },
    });
  });

  it("refus de l'API rendu tel quel", async () => {
    stubApi(() => ({ status: 409, body: { detail: "Période déjà facturée.", code: "conflict" } }));
    expect(await billing.createSubscriptionInvoiceAction(IDLE, form(invoice))).toEqual({
      status: "error",
      message: "Période déjà facturée.",
      errors: [],
    });
  });
});

describe("règlement reçu et annulation", () => {
  const payment = { amount: "1416000", method: "MOBILE_MONEY", received_on: "2027-01-15", reference: "MM-42" };

  it.each([
    [{ amount: "" }, "Montant invalide."],
    [{ amount: "-5" }, "Montant invalide."],
    [{ method: "CARTE" }, "Mode et date de réception requis."],
    [{ received_on: "" }, "Mode et date de réception requis."],
  ])("règlement invalide %j refusé sans appel", async (change, message) => {
    const sent = stubApi();
    expect(await billing.recordSubscriptionPaymentAction("f1", "cle-1", IDLE, form({ ...payment, ...change }))).toEqual({
      status: "error",
      message,
    });
    expect(sent).toEqual([]);
  });

  it("règlement : clé d'idempotence fournie par l'écran, note vide à null", async () => {
    const sent = stubApi(() => ({ status: 201, body: {} }));
    expect(await billing.recordSubscriptionPaymentAction("f1", "cle-1", IDLE, form(payment))).toEqual({
      status: "success",
      message: fr.common.saved,
    });
    expect(sent[0]).toEqual({
      method: "POST",
      path: `${base}/f1/payments`,
      body: {
        amount: "1416000",
        method: "MOBILE_MONEY",
        reference: "MM-42",
        received_on: "2027-01-15",
        idempotency_key: "cle-1",
        note: null,
      },
    });
  });

  it("règlement refusé (dépassement du solde) : erreur rendue", async () => {
    stubApi(() => ({ status: 409, body: { detail: "Le règlement dépasse le solde.", code: "conflict" } }));
    expect(await billing.recordSubscriptionPaymentAction("f1", "cle-1", IDLE, form(payment))).toMatchObject({
      status: "error",
      message: "Le règlement dépasse le solde.",
    });
  });

  it("annulation : motif d'au moins 10 caractères exigé", async () => {
    const sent = stubApi();
    expect(await billing.cancelSubscriptionInvoiceAction("f1", IDLE, form({ reason: "  erreur  " }))).toEqual({
      status: "error",
      message: "Motif d'au moins 10 caractères.",
    });
    expect(sent).toEqual([]);
    expect(await billing.cancelSubscriptionInvoiceAction("f1", IDLE, form({ reason: "Doublon de facturation" }))).toEqual({
      status: "success",
      message: fr.common.saved,
    });
    expect(sent[0]).toEqual({ method: "POST", path: `${base}/f1/cancellation`, body: { reason: "Doublon de facturation" } });
  });

  it("annulation refusée (facture réglée) : erreur rendue", async () => {
    stubApi(() => ({ status: 409, body: { detail: "Facture déjà réglée.", code: "conflict" } }));
    expect(await billing.cancelSubscriptionInvoiceAction("f1", IDLE, form({ reason: "Doublon de facturation" }))).toMatchObject({
      status: "error",
      message: "Facture déjà réglée.",
    });
  });
});
