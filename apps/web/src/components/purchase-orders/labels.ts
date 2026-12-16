import type { getPurchaseOrder, getPurchaseOrders } from "@/lib/dal";
import type { fr } from "@/lib/i18n/fr";

/** Types dérivés du DAL (import type : aucun import serveur au runtime). */
export type PurchaseOrdersPage = Awaited<ReturnType<typeof getPurchaseOrders>>;
export type PurchaseOrder = PurchaseOrdersPage["items"][number];
export type PurchaseOrderDetail = Awaited<ReturnType<typeof getPurchaseOrder>>;
export type Dictionary = typeof fr;

export const PURCHASE_ORDER_STATUSES = [
  "DRAFT",
  "SUBMITTED",
  "APPROVED",
  "REJECTED",
  "CANCELLED",
] as const;
export type PurchaseOrderStatus = (typeof PURCHASE_ORDER_STATUSES)[number];

export function orderStatusLabel(t: Dictionary, status: string): string {
  return (t.purchaseOrders.statuses as Record<string, string>)[status] ?? status;
}

export function orderStatusTone(
  status: string,
): "default" | "destructive" | "secondary" | "outline" {
  if (status === "REJECTED" || status === "CANCELLED") return "destructive";
  if (status === "DRAFT") return "secondary";
  if (status === "SUBMITTED") return "outline";
  return "default";
}

/** Quantité en millièmes (2500) → « 2,5 » sans aucun calcul flottant. */
export function formatQuantity(thousandths: number, locale: "fr" | "en" = "fr"): string {
  const value = BigInt(thousandths);
  const whole = (value / 1000n).toString();
  const fraction = (value % 1000n).toString().padStart(3, "0").replace(/0+$/, "");
  return fraction ? `${whole}${locale === "fr" ? "," : "."}${fraction}` : whole;
}
