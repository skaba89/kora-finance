/**
 * Origines supplémentaires autorisées pour les Server Actions (protection CSRF de
 * Next.js : l'origine de la requête doit correspondre à l'hôte).
 *
 * Uniquement pour l'aperçu bac à sable intégré en iframe (KORA_PREVIEW_EMBED=1),
 * dont la passerelle réécrit `x-forwarded-host`. Sans cette variable — production,
 * recette, démonstration — aucune origine tierce n'est acceptée. C12-A : ce réglage
 * était auparavant actif quelle que soit la variable.
 */
const PREVIEW_ORIGINS = ["*.space-z.ai", "preview-chat-6ba03784-73a3-4747-a1a6-4c134eb9d19e.space-z.ai"];

export function serverActionAllowedOrigins(env: Record<string, string | undefined>): string[] | undefined {
  return env.KORA_PREVIEW_EMBED === "1" ? [...PREVIEW_ORIGINS] : undefined;
}
