import type { NextRequest } from "next/server";

import { relayBillingPdf } from "@/lib/billing-pdf";

/** PDF d'un reçu de paiement d'abonnement (administration plateforme, BFF). */
export async function GET(
  request: NextRequest,
  { params }: RouteContext<"/[lang]/administration/facturation/recus/[paymentId]/pdf">,
) {
  return relayBillingPdf(request, "receipt", (await params).paymentId);
}
