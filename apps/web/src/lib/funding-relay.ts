import "server-only";

import { NextResponse } from "next/server";

/**
 * Relais d'un document du dossier de financement : flux sans mise en mémoire,
 * jamais en cache. En cas d'échec, message lisible ({detail} de l'API) plutôt
 * qu'un fichier corrompu.
 */
export async function relayFundingDocument(response: Response): Promise<NextResponse> {
  if (!response.ok || !response.body) {
    const detail = await response
      .json()
      .then((body: { detail?: unknown }) => (typeof body.detail === "string" ? body.detail : null))
      .catch(() => null);
    const status = [400, 401, 403, 404, 409, 429].includes(response.status) ? response.status : 502;
    return new NextResponse(detail ?? "Document indisponible.", {
      status,
      headers: { "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store" },
    });
  }
  return new NextResponse(response.body, {
    headers: {
      "Content-Type": response.headers.get("Content-Type") ?? "application/octet-stream",
      "Content-Disposition": response.headers.get("Content-Disposition") ?? "attachment",
      "Cache-Control": "private, no-store",
      "X-Content-Type-Options": "nosniff",
    },
  });
}
