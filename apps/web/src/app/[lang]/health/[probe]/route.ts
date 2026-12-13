import { connection, NextResponse } from "next/server";

import { isProbe, relayHealth } from "@/lib/health";

/**
 * Sondes publiques `/health/live` et `/health/ready` relayées depuis l'API (voir
 * `lib/health.ts`). Sans session, sans cache, statut seul.
 */
export async function GET(_request: Request, { params }: RouteContext<"/[lang]/health/[probe]">) {
  await connection();
  const { probe } = await params;
  if (!isProbe(probe)) return NextResponse.json({ status: "erreur" }, { status: 404 });
  const relay = await relayHealth(probe, process.env.KORA_API_INTERNAL_URL);
  return NextResponse.json(relay.body, {
    status: relay.status,
    headers: { "Cache-Control": "no-store" },
  });
}
