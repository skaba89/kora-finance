import { cookies } from "next/headers";
import { type NextRequest, NextResponse } from "next/server";

import { createApiClient } from "@/lib/api/client";
import { clientIp } from "@/lib/api/server";
import { isFundingKind } from "@/lib/funding";
import { relayFundingDocument } from "@/lib/funding-relay";
import { ACCESS_COOKIE } from "@/lib/session";

/**
 * Document figé d'un dossier de financement (BFF) : relayé en flux depuis l'API,
 * jamais recalculé. Réservé à `funding:share` et au module « funding » (contrôlés
 * par l'API).
 */
export async function GET(
  request: NextRequest,
  { params }: RouteContext<"/[lang]/dossiers/[companyId]/financement/documents/[packId]/[kind]">,
) {
  const { companyId, packId, kind } = await params;
  if (!isFundingKind(kind)) return new NextResponse("Document inconnu.", { status: 404 });
  const accessToken = (await cookies()).get(ACCESS_COOKIE)?.value;
  if (!accessToken) return NextResponse.redirect(new URL("/connexion", request.url));
  const api = createApiClient(fetch, { accessToken, clientIp: await clientIp() });
  const { response } = await api.GET("/api/v1/companies/{company_id}/funding/packs/{pack_id}/documents/{kind}", {
    params: { path: { company_id: companyId, pack_id: packId, kind } },
    parseAs: "stream",
  });
  return relayFundingDocument(response);
}
