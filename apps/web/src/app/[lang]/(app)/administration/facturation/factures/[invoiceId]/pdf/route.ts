import type { NextRequest } from "next/server";

import { relayBillingPdf } from "@/lib/billing-pdf";

/** PDF d'une facture d'abonnement (administration plateforme, BFF). */
export async function GET(
  request: NextRequest,
  { params }: RouteContext<"/[lang]/administration/facturation/factures/[invoiceId]/pdf">,
) {
  return relayBillingPdf(request, "invoice", (await params).invoiceId);
}
