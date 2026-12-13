/**
 * Relais des sondes de santé de l'API (KF-12) par le serveur web.
 *
 * En mode « proxy commun » (deploy/vps/compose.proxy-externe.yml), le reverse proxy
 * partagé envoie tout le domaine au serveur web : la route Caddy `/health/*` → API du
 * mode autonome n'existe pas, et la sonde externe `probe.sh` recevait la page de
 * connexion (307) au lieu du statut. Le serveur web relaie donc l'état de l'API, sans
 * jamais exposer autre chose qu'un statut `ok` | `erreur` (aucune donnée métier, aucun
 * détail d'erreur ni d'adresse interne).
 */

export const PROBES = ["live", "ready"] as const;
export type Probe = (typeof PROBES)[number];

export type HealthRelay = { status: number; body: { status: "ok" | "erreur" } };

const UNAVAILABLE: HealthRelay = { status: 503, body: { status: "erreur" } };

export function isProbe(value: string): value is Probe {
  return (PROBES as readonly string[]).includes(value);
}

export async function relayHealth(
  probe: Probe,
  baseUrl: string | undefined,
  fetchImpl: typeof fetch = fetch,
  timeoutMs = 5_000,
): Promise<HealthRelay> {
  if (!baseUrl) return UNAVAILABLE;
  try {
    const response = await fetchImpl(`${baseUrl.replace(/\/$/, "")}/health/${probe}`, {
      cache: "no-store",
      signal: AbortSignal.timeout(timeoutMs),
    });
    const payload: unknown = await response.json().catch(() => null);
    const ok =
      response.ok
      && typeof payload === "object"
      && payload !== null
      && (payload as { status?: unknown }).status === "ok";
    return ok ? { status: 200, body: { status: "ok" } } : UNAVAILABLE;
  } catch {
    // API injoignable ou délai dépassé : la sonde doit échouer, pas masquer la panne.
    return UNAVAILABLE;
  }
}
