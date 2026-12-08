import "server-only";

import { cookies } from "next/headers";
import { type NextRequest, NextResponse } from "next/server";

import { createApiClient } from "@/lib/api/client";
import { clientIp } from "@/lib/api/server";
import { ACCESS_COOKIE } from "@/lib/session";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

/**
 * Relais BFF des PDF de facturation d'abonnement (C02-A) : le navigateur n'appelle
 * jamais l'API ; le fichier passe en flux, sans cache.
 */
export async function relayBillingPdf(request: NextRequest, kind: "invoice" | "receipt", id: string) {
  if (!UUID.test(id)) return new NextResponse("Identifiant invalide.", { status: 400 });
  const accessToken = (await cookies()).get(ACCESS_COOKIE)?.value;
  if (!accessToken) return NextResponse.redirect(new URL("/connexion", request.url));
  const api = createApiClient(fetch, { accessToken, clientIp: await clientIp() });
  const { response } =
    kind === "invoice"
      ? await api.GET("/api/v1/platform/billing/invoices/{invoice_id}/pdf", {
          params: { path: { invoice_id: id } },
          parseAs: "stream",
        })
      : await api.GET("/api/v1/platform/billing/payments/{payment_id}/pdf", {
          params: { path: { payment_id: id } },
          parseAs: "stream",
        });
  if (!response.ok || !response.body) {
    const detail = await response
      .json()
      .then((body: { detail?: unknown }) => (typeof body.detail === "string" ? body.detail : null))
      .catch(() => null);
    const status = [401, 403, 404, 429].includes(response.status) ? response.status : 422;
    return new NextResponse(detail ?? "PDF impossible.", {
      status,
      headers: { "Content-Type": "text/plain; charset=utf-8" },
    });
  }
  return new NextResponse(response.body, {
    headers: {
      "Content-Type": response.headers.get("Content-Type") ?? "application/pdf",
      "Content-Disposition": response.headers.get("Content-Disposition") ?? "attachment",
      "Cache-Control": "no-store",
    },
  });
}
