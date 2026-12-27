import { afterEach, describe, expect, it, vi } from "vitest";

import { fr } from "@/lib/i18n/fr";
import { form, IDLE, nextHeadersMock, stubApi } from "@/test/server-actions";

vi.mock("next/headers", () => nextHeadersMock());
vi.mock("next/cache", () => ({ refresh: vi.fn(), revalidatePath: vi.fn() }));
vi.mock("next/navigation", () => ({
  redirect: (url: string) => {
    throw new Error(`redirection:${url}`);
  },
}));

const orders = await import("./purchase-orders");
const C = "c1";
const base = `/api/v1/companies/${C}/purchase-orders`;
const t = fr.purchaseOrders;

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("bon de commande (L03) : création", () => {
  it("ligne invalide signalée par son numéro, sans appel", async () => {
    const sent = stubApi();
    expect(
      await orders.createPurchaseOrderAction(C, IDLE, form({ partner_id: "f1", label_2: "Ciment", qty_2: "0", price_2: "95000" })),
    ).toEqual({ status: "error", message: t.lineInvalid.replace("{line}", "2") });
    expect(await orders.createPurchaseOrderAction(C, IDLE, form({ partner_id: "f1" }))).toEqual({
      status: "error",
      message: t.lineRequired,
    });
    expect(sent).toEqual([]);
  });

  it("corps émis : prix unitaire en chaîne, champs vides omis, redirection vers la fiche", async () => {
    const sent = stubApi(() => ({ status: 201, body: { id: "bc7" } }));
    await expect(
      orders.createPurchaseOrderAction(
        C,
        IDLE,
        form({ partner_id: "f1", expected_on: "2027-02-01", label_1: "Ciment", qty_1: "40", price_1: "95000" }),
      ),
    ).rejects.toThrow(`redirection:/dossiers/${C}/achats/commandes/bc7`);
    expect(sent).toHaveLength(1);
    const body = sent[0]?.body as Record<string, unknown> & { lines: Record<string, unknown>[] };
    expect(sent[0]).toMatchObject({ method: "POST", path: base });
    expect(Object.keys(body).sort()).toEqual(["expected_on", "lines", "partner_id"]);
    expect(body.lines).toHaveLength(1);
    expect(body.lines[0]).toMatchObject({ label: "Ciment", quantity: 40000, unit_price_ht: "95000" });
  });

  it("création refusée : erreur rendue, aucune redirection", async () => {
    stubApi(() => ({ status: 404, body: { detail: "Fournisseur introuvable.", code: "not_found" } }));
    expect(
      await orders.createPurchaseOrderAction(C, IDLE, form({ partner_id: "x", label_1: "Ciment", qty_1: "1", price_1: "10" })),
    ).toEqual({ status: "error", message: "Fournisseur introuvable.", errors: [] });
  });
});

describe("bon de commande : circuit d'approbation", () => {
  it("soumission, approbation, refus, annulation et facturation : routes, corps et messages", async () => {
    const sent = stubApi();
    expect(await orders.submitPurchaseOrderAction(C, "bc7", IDLE)).toEqual({ status: "success", message: t.submitted });
    expect(await orders.approvePurchaseOrderAction(C, "bc7", IDLE, form({ comment: "" }))).toEqual({
      status: "success",
      message: t.approved,
    });
    await orders.approvePurchaseOrderAction(C, "bc7", IDLE, form({ comment: " Budget validé " }));
    expect(await orders.rejectPurchaseOrderAction(C, "bc7", IDLE, form({ reason: "Prix trop élevé" }))).toEqual({
      status: "success",
      message: t.rejected,
    });
    expect(await orders.cancelPurchaseOrderAction(C, "bc7", IDLE, form({ reason: "Projet abandonné" }))).toEqual({
      status: "success",
      message: t.cancelled,
    });
    expect(await orders.invoicePurchaseOrderAction(C, "bc7", IDLE)).toEqual({ status: "success", message: t.invoiced });
    expect(sent.map(({ method, path, body }) => [method, path, body])).toEqual([
      ["POST", `${base}/bc7/submit`, undefined],
      ["POST", `${base}/bc7/approve`, { comment: null }],
      ["POST", `${base}/bc7/approve`, { comment: "Budget validé" }],
      ["POST", `${base}/bc7/reject`, { reason: "Prix trop élevé" }],
      ["POST", `${base}/bc7/cancel`, { reason: "Projet abandonné" }],
      ["POST", `${base}/bc7/invoice`, undefined],
    ]);
  });

  it("séparation des tâches imposée par l'API : le refus est rendu à chaque étape", async () => {
    stubApi(() => ({ status: 403, body: { detail: "Vous ne pouvez pas approuver votre propre bon.", code: "forbidden" } }));
    const refused = { status: "error", message: "Vous ne pouvez pas approuver votre propre bon.", errors: [] };
    expect(await orders.approvePurchaseOrderAction(C, "bc7", IDLE, form({}))).toEqual(refused);
    expect(await orders.submitPurchaseOrderAction(C, "bc7", IDLE)).toEqual(refused);
    expect(await orders.rejectPurchaseOrderAction(C, "bc7", IDLE, form({ reason: "x" }))).toEqual(refused);
    expect(await orders.cancelPurchaseOrderAction(C, "bc7", IDLE, form({ reason: "x" }))).toEqual(refused);
    expect(await orders.invoicePurchaseOrderAction(C, "bc7", IDLE)).toEqual(refused);
    expect(await orders.deletePurchaseOrderAction(C, "bc7", IDLE)).toEqual(refused);
  });

  it("suppression d'un brouillon : retour à la liste", async () => {
    const sent = stubApi(() => ({ status: 204 }));
    await expect(orders.deletePurchaseOrderAction(C, "bc7", IDLE)).rejects.toThrow(
      `redirection:/dossiers/${C}/achats/commandes`,
    );
    expect(sent[0]).toMatchObject({ method: "DELETE", path: `${base}/bc7` });
  });
});
