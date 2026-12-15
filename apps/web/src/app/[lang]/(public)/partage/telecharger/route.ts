import { type NextRequest, NextResponse } from "next/server";

import { publicApi } from "@/lib/api/server";
import { isFundingKind, isShareToken } from "@/lib/funding";
import { relayFundingDocument } from "@/lib/funding-relay";

/**
 * Téléchargement par le tiers destinataire (sans compte) : formulaire POST, jeton
 * dans le corps — jamais dans l'URL. Débit limité et journalisé par l'API.
 */
export async function POST(request: NextRequest) {
  const form = await request.formData().catch(() => null);
  const token = form?.get("token");
  const kind = form?.get("kind");
  if (typeof token !== "string" || typeof kind !== "string" || !isShareToken(token) || !isFundingKind(kind)) {
    return new NextResponse("Ce lien de consultation est invalide, expiré ou révoqué.", {
      status: 400,
      headers: { "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store" },
    });
  }
  const { response } = await (await publicApi()).POST("/api/v1/funding-shares/download", {
    body: { token, kind },
    parseAs: "stream",
  });
  return relayFundingDocument(response);
}
