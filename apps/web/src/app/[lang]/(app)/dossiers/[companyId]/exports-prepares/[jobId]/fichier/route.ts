import { cookies } from "next/headers";
import { type NextRequest, NextResponse } from "next/server";

import { createApiClient } from "@/lib/api/client";
import { clientIp } from "@/lib/api/server";
import { isJobId } from "@/lib/export-jobs";
import { ACCESS_COOKIE } from "@/lib/session";

/**
 * Téléchargement d'un export préparé (L16b, BFF) : l'API vérifie que le fichier
 * appartient à la personne connectée et n'a pas expiré ; il est relayé en flux.
 */
export async function GET(
  request: NextRequest,
  { params }: RouteContext<"/[lang]/dossiers/[companyId]/exports-prepares/[jobId]/fichier">,
) {
  const { companyId, jobId } = await params;
  if (!isJobId(jobId)) return new NextResponse("Export introuvable.", { status: 404 });
  const accessToken = (await cookies()).get(ACCESS_COOKIE)?.value;
  if (!accessToken) return NextResponse.redirect(new URL("/connexion", request.url));

  const api = createApiClient(fetch, { accessToken, clientIp: await clientIp() });
  const { response } = await api.GET("/api/v1/companies/{company_id}/export-jobs/{job_id}/file", {
    params: { path: { company_id: companyId, job_id: jobId } },
    parseAs: "stream",
  });
  if (!response.ok || !response.body) {
    const detail = await response
      .json()
      .then((body: { detail?: unknown }) => (typeof body.detail === "string" ? body.detail : null))
      .catch(() => null);
    return new NextResponse(detail ?? "Export indisponible.", {
      status: response.status === 401 ? 401 : response.status === 404 ? 404 : 503,
      headers: { "Content-Type": "text/plain; charset=utf-8" },
    });
  }
  return new NextResponse(response.body, {
    headers: {
      "Content-Type": response.headers.get("Content-Type") ?? "application/octet-stream",
      "Content-Disposition": response.headers.get("Content-Disposition") ?? "attachment",
      "Cache-Control": "no-store",
    },
  });
}
