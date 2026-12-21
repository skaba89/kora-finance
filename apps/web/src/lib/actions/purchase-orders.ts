"use server";

import { refresh } from "next/cache";
import { redirect } from "next/navigation";

import { api } from "@/lib/api/server";
import { actionDictionary, failure, field } from "@/lib/actions/support";
import type { ActionState } from "./state";
import { parseDocumentLines } from "@/lib/document-lines";

/** Bons de commande fournisseurs (L03) : brouillon → soumis (numéro BC sans
 * trou) → approuvé ou refusé → facturé ou annulé. Aucune de ces actions n'écrit
 * en comptabilité ; la séparation des tâches est imposée par l'API. */

type OrderPath = { company_id: string; order_id: string };

function orderPath(companyId: string, orderId: string): { path: OrderPath } {
  return { path: { company_id: companyId, order_id: orderId } };
}

/** Crée un brouillon puis ouvre sa fiche. */
export async function createPurchaseOrderAction(
  companyId: string,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const t = await actionDictionary();
  const parsed = parseDocumentLines((name) => field(formData, name));
  if (!parsed.ok) {
    return {
      status: "error",
      message: t.purchaseOrders.lineInvalid.replace("{line}", String(parsed.slot)),
    };
  }
  if (parsed.lines.length === 0) {
    return { status: "error", message: t.purchaseOrders.lineRequired };
  }
  const { data, error, response } = await (await api()).POST(
    "/api/v1/companies/{company_id}/purchase-orders",
    {
      params: { path: { company_id: companyId } },
      body: {
        partner_id: field(formData, "partner_id"),
        lines: parsed.lines.map((line) => ({
          ...line,
          // Montant entier transmis en chaîne de chiffres (type Money de l'API).
          unit_price_ht: String(line.unit_price_ht),
        })),
        order_date: field(formData, "order_date") || undefined,
        expected_on: field(formData, "expected_on") || undefined,
        reference: field(formData, "reference") || undefined,
        notes: field(formData, "notes") || undefined,
        budget_id: field(formData, "budget_id") || undefined,
      },
    },
  );
  if (!response.ok || !data) return failure(error);
  redirect(`/dossiers/${companyId}/achats/commandes/${data.id}`);
}

export async function submitPurchaseOrderAction(
  companyId: string,
  orderId: string,
  _: ActionState,
): Promise<ActionState> {
  const { error, response } = await (await api()).POST(
    "/api/v1/companies/{company_id}/purchase-orders/{order_id}/submit",
    { params: orderPath(companyId, orderId) },
  );
  if (!response.ok) return failure(error);
  const t = await actionDictionary();
  refresh();
  return { status: "success", message: t.purchaseOrders.submitted };
}

/** Suppression d'un brouillon (aucun numéro consommé) puis retour à la liste. */
export async function deletePurchaseOrderAction(
  companyId: string,
  orderId: string,
  _: ActionState,
): Promise<ActionState> {
  const { error, response } = await (await api()).DELETE(
    "/api/v1/companies/{company_id}/purchase-orders/{order_id}",
    { params: orderPath(companyId, orderId) },
  );
  if (!response.ok) return failure(error);
  redirect(`/dossiers/${companyId}/achats/commandes`);
}

export async function approvePurchaseOrderAction(
  companyId: string,
  orderId: string,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const { error, response } = await (await api()).POST(
    "/api/v1/companies/{company_id}/purchase-orders/{order_id}/approve",
    {
      params: orderPath(companyId, orderId),
      body: { comment: field(formData, "comment") || null },
    },
  );
  if (!response.ok) return failure(error);
  const t = await actionDictionary();
  refresh();
  return { status: "success", message: t.purchaseOrders.approved };
}

export async function rejectPurchaseOrderAction(
  companyId: string,
  orderId: string,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const { error, response } = await (await api()).POST(
    "/api/v1/companies/{company_id}/purchase-orders/{order_id}/reject",
    {
      params: orderPath(companyId, orderId),
      body: { reason: field(formData, "reason") },
    },
  );
  if (!response.ok) return failure(error);
  const t = await actionDictionary();
  refresh();
  return { status: "success", message: t.purchaseOrders.rejected };
}

export async function cancelPurchaseOrderAction(
  companyId: string,
  orderId: string,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const { error, response } = await (await api()).POST(
    "/api/v1/companies/{company_id}/purchase-orders/{order_id}/cancel",
    {
      params: orderPath(companyId, orderId),
      body: { reason: field(formData, "reason") },
    },
  );
  if (!response.ok) return failure(error);
  const t = await actionDictionary();
  refresh();
  return { status: "success", message: t.purchaseOrders.cancelled };
}

/** Crée le brouillon de facture fournisseur reprenant les lignes du bon. */
export async function invoicePurchaseOrderAction(
  companyId: string,
  orderId: string,
  _: ActionState,
): Promise<ActionState> {
  const { error, response } = await (await api()).POST(
    "/api/v1/companies/{company_id}/purchase-orders/{order_id}/invoice",
    { params: orderPath(companyId, orderId) },
  );
  if (!response.ok) return failure(error);
  const t = await actionDictionary();
  refresh();
  return { status: "success", message: t.purchaseOrders.invoiced };
}
