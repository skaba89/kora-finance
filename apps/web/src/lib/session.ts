/**
 * Cookies de session du BFF (backend-for-frontend).
 *
 * Les jetons ne sont jamais exposés au JavaScript du navigateur : cookies httpOnly,
 * lus uniquement par le serveur Next (proxy, Server Components, Server Actions).
 * Ce module ne dépend que de constantes : il est utilisable dans `proxy.ts`.
 */

export const ACCESS_COOKIE = "kora_at";
export const REFRESH_COOKIE = "kora_rt";
export const MFA_COOKIE = "kora_mfa";
export const LOCALE_COOKIE = "kora_locale";

/** Marge avant expiration à partir de laquelle le proxy renouvelle le jeton d'accès. */
export const ACCESS_REFRESH_MARGIN_SECONDS = 60;
export const REFRESH_MAX_AGE_SECONDS = 30 * 24 * 3600;

export type CookieOptions = {
  httpOnly: boolean;
  secure: boolean;
  sameSite: "lax" | "strict" | "none";
  path: string;
  maxAge: number;
};

export function secureCookies(): boolean {
  // En local (HTTP), un cookie « Secure » ne serait jamais renvoyé par le navigateur.
  return (process.env.KORA_PUBLIC_URL ?? "").startsWith("https://");
}

export function cookieOptions(maxAge: number): CookieOptions {
  // KORA_PREVIEW_EMBED=1 : preview bac à sable uniquement (iframe de l'aperçu du
  // chat). En contexte tiers, le navigateur n'envoie que des cookies
  // `SameSite=None; Secure` — en production, le comportement reste `Lax`.
  const embed = process.env.KORA_PREVIEW_EMBED === "1";
  return {
    httpOnly: true,
    secure: secureCookies() || embed,
    sameSite: embed ? "none" : "lax",
    path: "/",
    maxAge,
  };
}

/** Lit l'expiration (`exp`) d'un JWT sans vérifier sa signature : l'API, elle, vérifie. */
export function jwtExpiresAt(token: string): number | null {
  const payload = token.split(".")[1];
  if (!payload) return null;
  try {
    const json = JSON.parse(Buffer.from(payload, "base64url").toString("utf8")) as {
      exp?: unknown;
    };
    return typeof json.exp === "number" ? json.exp : null;
  } catch {
    return null;
  }
}

export function isFresh(token: string | undefined, nowSeconds = Date.now() / 1000): boolean {
  if (!token) return false;
  const exp = jwtExpiresAt(token);
  return exp !== null && exp - nowSeconds > ACCESS_REFRESH_MARGIN_SECONDS;
}

/**
 * Destination de retour après connexion : chemin interne uniquement (pas d'open redirect).
 * Les caractères de contrôle et espaces sont refusés : l'analyseur d'URL des navigateurs
 * supprime tabulations et sauts de ligne, si bien que « /\t/site.tiers » deviendrait
 * « //site.tiers » (adresse externe). C12-A.
 */
export function safeNextPath(value: string | null | undefined): string {
  const unsafe = (char: string) => char === "\\" || /\s/.test(char) || char.charCodeAt(0) < 0x20 || char.charCodeAt(0) === 0x7f;
  if (!value || !value.startsWith("/") || value.startsWith("//") || [...value].some(unsafe)) {
    return "/dossiers";
  }
  return value;
}
