/**
 * Harnais des tests de Server Actions : le VRAI client API (`api()`, openapi-fetch) tourne
 * contre un `fetch` simulé. On vérifie donc la requête HTTP réellement émise (méthode,
 * chemin, corps JSON) et le traitement de la réponse, sans réseau ni serveur Next.
 *
 * Chaque fichier de test déclare lui-même, en tête (vi.mock est remonté par fichier) :
 *   vi.mock("next/headers", () => nextHeadersMock());
 *   vi.mock("next/cache", () => ({ refresh: vi.fn(), revalidatePath: vi.fn() }));
 */
import { vi } from "vitest";

export type SentRequest = { method: string; path: string; body: unknown };

/** En-têtes des requêtes du dernier `stubApi`, dans l'ordre d'envoi (hors `SentRequest`
 * pour garder des comparaisons lisibles). */
export const sentHeaders: Headers[] = [];
export type Reply = { status: number; body?: unknown };

/** Cookies de session : jeton d'accès présent, langue française par défaut. */
export function nextHeadersMock() {
  return {
    cookies: async () => ({
      get: (name: string) => (name === "kora_at" ? { name, value: "jeton-essai" } : undefined),
    }),
    headers: async () => new Headers(),
  };
}

/**
 * Remplace `fetch` : chaque requête est consignée, la réponse vient de `reply`
 * (200 `{}` par défaut). Renvoie la liste des requêtes émises.
 */
export function stubApi(reply: (request: SentRequest) => Reply = () => ({ status: 200, body: {} })) {
  vi.stubEnv("KORA_API_INTERNAL_URL", "http://api.essai");
  const sent: SentRequest[] = [];
  sentHeaders.length = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: Request | string | URL, init?: RequestInit) => {
      const request = input instanceof Request ? input : new Request(input, init);
      const text = await request.clone().text();
      const url = new URL(request.url);
      const json = (request.headers.get("Content-Type") ?? "").includes("json");
      const sentBody = text ? (json ? JSON.parse(text) : text) : undefined;
      const entry = { method: request.method, path: url.pathname + url.search, body: sentBody };
      sent.push(entry);
      sentHeaders.push(request.headers);
      const { status, body } = reply(entry);
      return new Response(body === undefined || status === 204 ? null : JSON.stringify(body), {
        status,
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
  return sent;
}

/** Formulaire à partir d'un objet (valeurs textuelles). */
export function form(values: Record<string, string>): FormData {
  const data = new FormData();
  for (const [name, value] of Object.entries(values)) data.set(name, value);
  return data;
}

export const IDLE = { status: "idle" } as const;
