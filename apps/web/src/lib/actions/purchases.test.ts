import { afterEach, describe, expect, it, vi } from "vitest";

import { fr } from "@/lib/i18n/fr";
import { form, IDLE, nextHeadersMock, stubApi } from "@/test/server-actions";

vi.mock("next/headers", () => nextHeadersMock());
vi.mock("next/cache", () => ({ refresh: vi.fn(), revalidatePath: vi.fn() }));

const purchases = await import("./purchases");
const C = "c1";
const base = `/api/v1/companies/${C}`;
const t = fr.purchases;

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("actions d'achats : saisie refusée avant tout appel", () => {
  it.each([
    ["type inconnu", () => purchases.createPurchaseDocumentAction(C, IDLE, form({ doc_kind: "invoice" })), "Type de document inconnu."],
    [
      "ligne avec quantité nulle",
      () =>
        purchases.createPurchaseDocumentAction(
          C,
          IDLE,
          form({ doc_kind: "supplier_invoice", label_2: "Loyer", qty_2: "0", price_2: "100" }),
        ),
      t.lineInvalid.replace("{line}", "2"),
    ],
    ["aucune ligne", () => purchases.createPurchaseDocumentAction(C, IDLE, form({ doc_kind: "supplier_credit_note" })), t.lineRequired],
    ["décaissement sans facture", () => purchases.createPurchasePaymentAction(C, IDLE, form({ amount: "100" })), t.paymentAmountRequired],
    ["décaissement décimal", () => purchases.createPurchasePaymentAction(C, IDLE, form({ document_id: "d1", amount: "10,5" })), t.paymentAmountRequired],
    ["avance sans fournisseur", () => purchases.createAdvanceAction(C, IDLE, form({ amount: "100" })), t.advanceAmountRequired],
    ["affectation nulle", () => purchases.allocatePurchasePaymentAction(C, "r1", IDLE, form({ document_id: "d1", target: "0" })), t.allocationTargetRequired],
    ["remboursement vide", () => purchases.refundPurchasePaymentAction(C, "r1", IDLE, form({ amount: "" })), t.refundAmountRequired],
  ])("%s", async (_name, run, message) => {
    const sent = stubApi();
    expect(await run()).toEqual({ status: "error", message });
    expect(sent).toEqual([]);
  });
});

describe("actions d'achats : requête émise", () => {
  it("facture fournisseur : référence conservée, ligne exonérée par défaut", async () => {
    const sent = stubApi(() => ({ status: 201, body: {} }));
    const state = await purchases.createPurchaseDocumentAction(
      C,
      IDLE,
      form({ doc_kind: "supplier_invoice", partner_id: "f1", reference: "FAC-889", label_1: "Loyer", qty_1: "1", price_1: "3000000" }),
    );
    expect(state).toEqual({ status: "success", message: fr.common.saved });
    expect(sent[0]).toEqual({
      method: "POST",
      path: `${base}/purchases`,
      body: {
        doc_kind: "supplier_invoice",
        partner_id: "f1",
        lines: [{ label: "Loyer", quantity: 1000, unit_price_ht: "3000000", discount_bp: 0, tax_exempt_reason: "Exonéré" }],
        reference: "FAC-889",
      },
    });
  });

  it("décaissement : virement par défaut, montant en chaîne", async () => {
    const sent = stubApi();
    await purchases.createPurchasePaymentAction(C, IDLE, form({ document_id: "d1", amount: "125000", paid_on: "2026-12-20" }));
    expect(sent[0]?.body).toEqual({
      paid_on: "2026-12-20",
      method: "BANK_TRANSFER",
      allocations: [{ document_id: "d1", amount: "125000" }],
    });
  });

  it("avance, affectation et remboursement : montants en chaîne", async () => {
    const sent = stubApi();
    await purchases.createAdvanceAction(C, IDLE, form({ partner_id: "f1", amount: "70000", paid_on: "2026-12-02" }));
    await purchases.allocatePurchasePaymentAction(C, "r1", IDLE, form({ document_id: "d1", target: "40000" }));
    await purchases.refundPurchasePaymentAction(C, "r1", IDLE, form({ amount: "30000", refunded_on: "2026-12-10", method: "CASH" }));
    expect(sent).toEqual([
      {
        method: "POST",
        path: `${base}/purchase-payments`,
        body: { paid_on: "2026-12-02", method: "BANK_TRANSFER", allocations: [], amount: "70000", partner_id: "f1" },
      },
      {
        method: "POST",
        path: `${base}/purchase-payments/r1/allocations`,
        body: { allocations: [{ document_id: "d1", amount: "40000" }] },
      },
      {
        method: "POST",
        path: `${base}/purchase-payments/r1/refund`,
        body: { refunded_on: "2026-12-10", method: "CASH", amount: "30000" },
      },
    ]);
  });

  const simple: [string, () => Promise<unknown>, string, string, string][] = [
    ["émission", () => purchases.issuePurchaseDocumentAction(C, "d1", IDLE), "POST", "/purchases/d1/issue", t.issued],
    ["annulation", () => purchases.cancelPurchaseInvoiceAction(C, "d1", IDLE), "POST", "/purchases/d1/cancel", t.cancelled],
    ["suppression", () => purchases.deletePurchaseDocumentAction(C, "d1", IDLE), "DELETE", "/purchases/d1", t.deleted],
    ["suppression du décaissement", () => purchases.deletePurchasePaymentAction(C, "r1", IDLE), "DELETE", "/purchase-payments/r1", t.paymentDeleted],
    ["comptabilisation", () => purchases.postPurchaseDocumentEntryAction(C, "d1", IDLE), "POST", "/purchases/d1/entry", t.posted],
    ["comptabilisation du décaissement", () => purchases.postPurchasePaymentEntryAction(C, "r1", IDLE), "POST", "/purchase-payments/r1/entry", t.paymentPosted],
    ["suppression du remboursement", () => purchases.deletePurchaseRefundAction(C, "b1", IDLE), "DELETE", "/purchase-payment-refunds/b1", t.refundDeleted],
    ["transfert d'avance", () => purchases.postPurchaseAllocationEntryAction(C, "r1", IDLE), "POST", "/purchase-payments/r1/allocation-entry", t.allocationEntryPosted],
    ["comptabilisation du remboursement", () => purchases.postPurchaseRefundEntryAction(C, "b1", IDLE), "POST", "/purchase-payment-refunds/b1/entry", t.refundEntryPosted],
  ];

  it.each(simple)("%s : bonne route, message de succès", async (_name, run, method, path, message) => {
    const sent = stubApi(() => ({ status: method === "DELETE" ? 204 : 200, body: {} }));
    expect(await run()).toEqual({ status: "success", message });
    expect(sent.map((r) => [r.method, r.path])).toEqual([[method, `${base}${path}`]]);
  });

  it.each(simple)("%s : l'erreur de l'API est rendue telle quelle", async (_name, run) => {
    stubApi(() => ({ status: 409, body: { detail: "Déjà comptabilisé.", code: "conflit" } }));
    expect(await run()).toEqual({ status: "error", message: "Déjà comptabilisé.", errors: [] });
  });
});
