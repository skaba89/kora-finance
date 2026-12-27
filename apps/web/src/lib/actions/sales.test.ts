import { afterEach, describe, expect, it, vi } from "vitest";

import { fr } from "@/lib/i18n/fr";
import { form, IDLE, nextHeadersMock, stubApi } from "@/test/server-actions";

vi.mock("next/headers", () => nextHeadersMock());
vi.mock("next/cache", () => ({ refresh: vi.fn(), revalidatePath: vi.fn() }));

const sales = await import("./sales");
const C = "c1";
const base = `/api/v1/companies/${C}`;

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("actions de ventes : saisie refusée avant tout appel", () => {
  it("type de document inconnu", async () => {
    const sent = stubApi();
    const state = await sales.createDocumentAction(C, IDLE, form({ doc_kind: "bon" }));
    expect(state).toEqual({ status: "error", message: "Type de document inconnu." });
    expect(sent).toEqual([]);
  });

  it("ligne mal renseignée : son numéro est renvoyé, rien n'est arrondi", async () => {
    const sent = stubApi();
    const state = await sales.createDocumentAction(
      C,
      IDLE,
      form({ doc_kind: "invoice", label_1: "Conseil", qty_1: "1", price_1: "12,5" }),
    );
    expect(state).toEqual({ status: "error", message: fr.sales.lineInvalid.replace("{line}", "1") });
    expect(sent).toEqual([]);
  });

  it("aucune ligne", async () => {
    const sent = stubApi();
    const state = await sales.createDocumentAction(C, IDLE, form({ doc_kind: "quote" }));
    expect(state).toEqual({ status: "error", message: fr.sales.lineRequired });
    expect(sent).toEqual([]);
  });

  it.each([["0"], ["-5"], ["1e3"], ["9007199254740993"], [""]])("règlement de montant %s refusé", async (amount) => {
    const sent = stubApi();
    const state = await sales.createPaymentAction(C, IDLE, form({ document_id: "d1", amount }));
    expect(state).toEqual({ status: "error", message: fr.sales.paymentAmountRequired });
    expect(sent).toEqual([]);
  });

  it("acompte sans client", async () => {
    const sent = stubApi();
    const state = await sales.createDepositAction(C, IDLE, form({ amount: "1000" }));
    expect(state).toEqual({ status: "error", message: fr.sales.acompteAmountRequired });
    expect(sent).toEqual([]);
  });

  it("relance et email sans document, politique sans échéancier", async () => {
    const sent = stubApi();
    expect(await sales.createReminderAction(C, IDLE, form({}))).toEqual({
      status: "error",
      message: fr.sales.reminderDocRequired,
    });
    expect(await sales.sendDocumentEmailAction(C, IDLE, form({}))).toEqual({
      status: "error",
      message: fr.sales.emailDocRequired,
    });
    for (const offsets of ["", "a, b"]) {
      expect(await sales.updateReminderPolicyAction(C, IDLE, form({ offsets_days: offsets }))).toEqual({
        status: "error",
        message: fr.sales.autoOffsetsRequired,
      });
    }
    expect(sent).toEqual([]);
  });
});

describe("actions de ventes : requête émise", () => {
  it("facture brouillon : prix en chaîne de chiffres, quantité en millièmes, champs vides omis", async () => {
    const sent = stubApi(() => ({ status: 201, body: {} }));
    const state = await sales.createDocumentAction(
      C,
      IDLE,
      form({
        doc_kind: "invoice",
        partner_id: "p1",
        label_1: "Conseil",
        qty_1: "1,5",
        price_1: "250000",
        discount_1: "12,5",
        tax_mode_1: "rate",
        tax_rate_1: "t1",
        due_on: "2027-01-31",
        notes: "",
      }),
    );
    expect(state).toEqual({ status: "success", message: fr.common.saved });
    expect(sent).toEqual([
      {
        method: "POST",
        path: `${base}/sales`,
        body: {
          doc_kind: "invoice",
          partner_id: "p1",
          lines: [{ label: "Conseil", quantity: 1500, unit_price_ht: "250000", discount_bp: 1250, tax_rate_id: "t1" }],
          due_on: "2027-01-31",
        },
      },
    ]);
  });

  it("règlement : montant entier en chaîne, mode et date transmis", async () => {
    const sent = stubApi();
    await sales.createPaymentAction(
      C,
      IDLE,
      form({ document_id: "d1", amount: "9 000 000", method: "MOBILE_MONEY", paid_on: "2026-12-27" }),
    );
    expect(sent[0]).toEqual({
      method: "POST",
      path: `${base}/payments`,
      body: {
        paid_on: "2026-12-27",
        method: "MOBILE_MONEY",
        allocations: [{ document_id: "d1", amount: "9000000" }],
      },
    });
  });

  it("acompte : sans affectation, montant et client", async () => {
    const sent = stubApi();
    const state = await sales.createDepositAction(
      C,
      IDLE,
      form({ partner_id: "p1", amount: "50000", paid_on: "2026-12-01" }),
    );
    expect(state).toEqual({ status: "success", message: fr.sales.acompteRecorded });
    expect(sent[0]?.body).toEqual({
      paid_on: "2026-12-01",
      method: "CASH",
      allocations: [],
      amount: "50000",
      partner_id: "p1",
    });
  });

  it("politique de relance : échéancier lu, options cochées", async () => {
    const sent = stubApi();
    await sales.updateReminderPolicyAction(
      C,
      IDLE,
      form({ offsets_days: "1, 7, x, 15", enabled: "on", ai_message: "" }),
    );
    expect(sent[0]).toEqual({
      method: "PUT",
      path: `${base}/reminders/policy`,
      body: { enabled: true, offsets_days: [1, 7, 15], ai_message: false },
    });
  });

  it("email du document : adresse explicite transmise", async () => {
    const sent = stubApi();
    await sales.sendDocumentEmailAction(C, IDLE, form({ document_id: "d1", to: "client@exemple.test" }));
    expect(sent[0]).toEqual({ method: "POST", path: `${base}/sales/d1/email`, body: { to: "client@exemple.test" } });
  });

  const simple: [string, (s: typeof IDLE) => Promise<unknown>, string, string, string][] = [
    ["émission", (s) => sales.issueDocumentAction(C, "d1", s), "POST", "/sales/d1/issue", fr.sales.issued],
    ["envoi du devis", (s) => sales.sendQuoteAction(C, "d1", s), "POST", "/sales/d1/send", fr.sales.sent],
    ["décision du devis", (s) => sales.decideQuoteAction(C, "d1", true, s), "POST", "/sales/d1/decision", fr.common.saved],
    ["conversion", (s) => sales.convertQuoteAction(C, "d1", s), "POST", "/sales/d1/convert", fr.sales.converted],
    ["annulation", (s) => sales.cancelInvoiceAction(C, "d1", s), "POST", "/sales/d1/cancel", fr.sales.cancelled],
    ["suppression", (s) => sales.deleteDocumentAction(C, "d1", s), "DELETE", "/sales/d1", fr.sales.deleted],
    ["suppression du règlement", (s) => sales.deletePaymentAction(C, "r1", s), "DELETE", "/payments/r1", fr.sales.paymentDeleted],
    ["renvoi de relance", (s) => sales.resendReminderAction(C, "m1", s), "POST", "/reminders/m1/resend", fr.sales.reminderResent],
    ["comptabilisation", (s) => sales.postDocumentEntryAction(C, "d1", s), "POST", "/sales/d1/entry", fr.sales.posted],
    ["comptabilisation du règlement", (s) => sales.postPaymentEntryAction(C, "r1", s), "POST", "/payments/r1/entry", fr.sales.paymentPosted],
    ["suppression du remboursement", (s) => sales.deleteRefundAction(C, "b1", s), "DELETE", "/payment-refunds/b1", fr.sales.refundDeleted],
    ["transfert d'acompte", (s) => sales.postAllocationEntryAction(C, "r1", s), "POST", "/payments/r1/allocation-entry", fr.sales.allocationEntryPosted],
    ["comptabilisation du remboursement", (s) => sales.postRefundEntryAction(C, "b1", s), "POST", "/payment-refunds/b1/entry", fr.sales.refundEntryPosted],
  ];

  it.each(simple)("%s : bonne route, message de succès", async (_name, run, method, path, message) => {
    const sent = stubApi(() => ({ status: method === "DELETE" ? 204 : 200, body: {} }));
    expect(await run(IDLE)).toEqual({ status: "success", message });
    expect(sent.map((r) => [r.method, r.path])).toEqual([[method, `${base}${path}`]]);
  });

  it.each(simple)("%s : l'erreur de l'API est rendue telle quelle", async (_name, run) => {
    stubApi(() => ({ status: 409, body: { detail: "Déjà fait.", code: "conflit" } }));
    expect(await run(IDLE)).toEqual({ status: "error", message: "Déjà fait.", errors: [] });
  });

  it("affectation et remboursement d'un acompte : montants en chaîne", async () => {
    const sent = stubApi();
    expect(await sales.allocatePaymentAction(C, "r1", IDLE, form({ document_id: "d1", target: "20000" }))).toEqual({
      status: "success",
      message: fr.sales.allocationsAdded,
    });
    expect(await sales.refundPaymentAction(C, "r1", IDLE, form({ amount: "5000", refunded_on: "2026-12-15" }))).toEqual({
      status: "success",
      message: fr.sales.refundRecorded,
    });
    expect(sent).toEqual([
      { method: "POST", path: `${base}/payments/r1/allocations`, body: { allocations: [{ document_id: "d1", amount: "20000" }] } },
      { method: "POST", path: `${base}/payments/r1/refund`, body: { refunded_on: "2026-12-15", method: "CASH", amount: "5000" } },
    ]);
  });

  it("affectation et remboursement refusés sans montant valide", async () => {
    const sent = stubApi();
    expect(await sales.allocatePaymentAction(C, "r1", IDLE, form({ document_id: "d1", target: "-1" }))).toEqual({
      status: "error",
      message: fr.sales.allocationTargetRequired,
    });
    expect(await sales.refundPaymentAction(C, "r1", IDLE, form({ amount: "1.5" }))).toEqual({
      status: "error",
      message: fr.sales.refundAmountRequired,
    });
    expect(sent).toEqual([]);
  });

  it("échéancier : tranches vides ignorées, montants en chaîne, note facultative", async () => {
    const sent = stubApi();
    const state = await sales.updateScheduleAction(
      C,
      IDLE,
      form({
        document_id: "d1",
        expected_on_1: "2027-01-15",
        expected_amount_1: "100000",
        note_1: "Premier versement",
        expected_on_3: "2027-02-15",
        expected_amount_3: "50000",
      }),
    );
    expect(state).toEqual({ status: "success", message: fr.sales.scheduleSaved });
    expect(sent[0]).toEqual({
      method: "PUT",
      path: `${base}/sales/d1/schedule`,
      body: {
        lines: [
          { expected_on: "2027-01-15", expected_amount: "100000", note: "Premier versement" },
          { expected_on: "2027-02-15", expected_amount: "50000" },
        ],
      },
    });
  });

  it.each([
    [{}, fr.sales.scheduleDocRequired],
    [{ document_id: "d1" }, fr.sales.scheduleLinesRequired],
    [{ document_id: "d1", expected_amount_2: "1000" }, fr.sales.scheduleLineIncomplete],
    [{ document_id: "d1", expected_on_1: "2027-01-01", expected_amount_1: "0" }, fr.sales.scheduleLineIncomplete],
  ])("échéancier refusé avant tout appel (%j)", async (values, message) => {
    const sent = stubApi();
    expect(await sales.updateScheduleAction(C, IDLE, form(values))).toEqual({ status: "error", message });
    expect(sent).toEqual([]);
  });

  it("erreur de validation FastAPI : messages listés, texte générique", async () => {
    stubApi(() => ({ status: 422, body: { detail: [{ msg: "champ requis" }, { msg: "trop long" }] } }));
    const state = await sales.createReminderAction(C, IDLE, form({ document_id: "d1" }));
    expect(state).toEqual({ status: "error", message: fr.common.unexpectedError, errors: ["champ requis", "trop long"] });
  });
});
