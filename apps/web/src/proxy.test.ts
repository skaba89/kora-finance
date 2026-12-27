// @vitest-environment node
import { NextRequest } from "next/server";
import { afterEach, describe, expect, it, vi } from "vitest";

import { proxy } from "./proxy";

/** JWT non signé : le proxy ne lit que `exp` (l'API vérifie la signature). */
function jwt(expSeconds: number): string {
  const part = (value: object) => Buffer.from(JSON.stringify(value)).toString("base64url");
  return `${part({ alg: "none" })}.${part({ exp: expSeconds })}.signature`;
}
const FRESH = jwt(Math.floor(Date.now() / 1000) + 3600);
const STALE = jwt(Math.floor(Date.now() / 1000) - 10);

function request(path: string, cookies: Record<string, string> = {}, headers: Record<string, string> = {}) {
  const cookie = Object.entries(cookies)
    .map(([name, value]) => `${name}=${value}`)
    .join("; ");
  return new NextRequest(`http://kora.test${path}`, { headers: { ...(cookie ? { cookie } : {}), ...headers } });
}

const location = (response: Response) => response.headers.get("location");
const rewrite = (response: Response) => response.headers.get("x-middleware-rewrite");

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
  vi.restoreAllMocks();
});

describe("garde des pages", () => {
  it("sans session : connexion, avec la page demandée en retour", async () => {
    const response = await proxy(request("/dossiers/c1/ecritures?page=2"));
    expect(location(response)).toBe("http://kora.test/connexion?suivant=%2Fdossiers%2Fc1%2Fecritures%3Fpage%3D2");
  });

  it("accueil et pages publiques : servis sans session, réécrits dans la langue", async () => {
    expect(rewrite(await proxy(request("/")))).toBe("http://kora.test/fr");
    expect(rewrite(await proxy(request("/connexion", { kora_locale: "en" })))).toBe("http://kora.test/en/connexion");
    expect(rewrite(await proxy(request("/hors-connexion/saisie")))).toBe("http://kora.test/fr/hors-connexion/saisie");
    expect(rewrite(await proxy(request("/health/ready")))).toBe("http://kora.test/fr/health/ready");
  });

  it("langue inconnue dans le cookie : français ; préfixe explicite prioritaire", async () => {
    expect(rewrite(await proxy(request("/connexion", { kora_locale: "de" })))).toBe("http://kora.test/fr/connexion");
    expect(rewrite(await proxy(request("/en/connexion", { kora_locale: "fr" })))).toBe("http://kora.test/en/connexion");
  });

  it("avec session : l'accueil et les pages visiteurs mènent aux dossiers", async () => {
    const session = { kora_at: FRESH };
    expect(location(await proxy(request("/", session)))).toBe("http://kora.test/dossiers");
    expect(location(await proxy(request("/inscription", session)))).toBe("http://kora.test/dossiers");
    expect(rewrite(await proxy(request("/dossiers", session)))).toBe("http://kora.test/fr/dossiers");
  });

  it("vérification 2FA sans jeton MFA : retour à la connexion", async () => {
    expect(location(await proxy(request("/connexion/verification")))).toBe("http://kora.test/connexion");
    expect(rewrite(await proxy(request("/connexion/verification", { kora_mfa: "m" })))).toBe(
      "http://kora.test/fr/connexion/verification",
    );
  });

  it("préfixe proche d'une page publique : reste protégé", async () => {
    expect(location(await proxy(request("/partage-interne")))).toContain("/connexion?suivant=");
  });
});

describe("en-têtes de sécurité", () => {
  it("CSP stricte, aucun cadre, jeton d'URL sans Referer", async () => {
    const response = await proxy(request("/invitation/abc"));
    const csp = response.headers.get("content-security-policy") ?? "";
    expect(csp).toContain("frame-ancestors 'none'");
    expect(csp).toContain("object-src 'none'");
    expect(csp).not.toContain("unsafe-eval");
    expect(csp).not.toContain("upgrade-insecure-requests");
    expect(response.headers.get("referrer-policy")).toBe("no-referrer");
    expect(response.headers.get("x-content-type-options")).toBe("nosniff");
    expect((await proxy(request("/connexion"))).headers.get("referrer-policy")).toBe("strict-origin-when-cross-origin");
  });

  it("HTTPS : requêtes non sécurisées remontées ; les redirections portent aussi la CSP", async () => {
    vi.stubEnv("KORA_PUBLIC_URL", "https://kora.exemple");
    const response = await proxy(request("/dossiers"));
    expect(location(response)).toContain("/connexion");
    expect(response.headers.get("content-security-policy")).toContain("upgrade-insecure-requests");
  });
});

describe("renouvellement de session", () => {
  function stubRefresh(status: number, body?: object) {
    vi.stubEnv("KORA_API_INTERNAL_URL", "http://api.essai");
    const calls: { url: string; body: unknown; forwarded: string | null }[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init: RequestInit) => {
        calls.push({
          url,
          body: JSON.parse(String(init.body)),
          forwarded: new Headers(init.headers).get("X-Forwarded-For"),
        });
        return new Response(body ? JSON.stringify(body) : null, { status });
      }),
    );
    return calls;
  }

  it("jeton d'accès expiré : renouvelé, nouveaux cookies et page servie", async () => {
    const calls = stubRefresh(200, { access_token: FRESH, refresh_token: "rt-2", expires_in: 900 });
    const response = await proxy(
      request("/dossiers", { kora_at: STALE, kora_rt: "rt-1" }, { "x-forwarded-for": "forgé, 10.0.0.7" }),
    );
    // Seule la dernière adresse (posée par le proxy de confiance) est transmise.
    expect(calls).toEqual([{ url: "http://api.essai/api/v1/auth/refresh", body: { refresh_token: "rt-1" }, forwarded: "10.0.0.7" }]);
    expect(rewrite(response)).toBe("http://kora.test/fr/dossiers");
    expect(response.cookies.get("kora_at")?.value).toBe(FRESH);
    expect(response.cookies.get("kora_rt")).toMatchObject({ value: "rt-2", httpOnly: true, maxAge: 30 * 24 * 3600 });
    // Le rendu de cette même requête lit déjà le nouveau jeton.
    expect(response.headers.get("x-middleware-request-cookie")).toContain("kora_rt=rt-2");
  });

  it("session révoquée (401) : cookies effacés, retour à la connexion", async () => {
    stubRefresh(401);
    const response = await proxy(request("/dossiers", { kora_at: STALE, kora_rt: "rt-1" }));
    expect(location(response)).toContain("/connexion?suivant=%2Fdossiers");
    expect(response.cookies.get("kora_at")?.value).toBe("");
    expect(response.cookies.get("kora_rt")?.value).toBe("");
  });

  it("API injoignable : session conservée, erreur journalisée", async () => {
    stubRefresh(503);
    const log = vi.spyOn(console, "error").mockImplementation(() => undefined);
    const response = await proxy(request("/dossiers", { kora_at: STALE, kora_rt: "rt-1" }));
    expect(log).toHaveBeenCalledOnce();
    expect(response.cookies.get("kora_rt")).toBeUndefined();
    // Jeton d'accès expiré mais présent : la page s'affiche et signalera l'erreur.
    expect(rewrite(response)).toBe("http://kora.test/fr/dossiers");
  });

  it("jeton frais : aucun appel de renouvellement", async () => {
    const calls = stubRefresh(200, {});
    await proxy(request("/dossiers", { kora_at: FRESH, kora_rt: "rt-1" }));
    expect(calls).toEqual([]);
  });
});
