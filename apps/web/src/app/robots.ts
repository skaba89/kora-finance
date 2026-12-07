import type { MetadataRoute } from "next";
import { connection } from "next/server";

import { publicBaseUrl } from "@/lib/landing";

const PRIVATE = [
  "/dossiers",
  "/cabinets",
  "/administration",
  "/compte",
  "/hors-connexion",
  "/invitation",
  "/verification-email",
  "/reinitialisation-mot-de-passe",
  "/fr/",
  "/en/",
];

/** La page publique est indexable ; l'espace connecté et les pages à jeton ne le sont pas.
 * « /fr/ » et « /en/ » : seules « /fr » et « /en » (accueil) sont des URL canoniques. */
export default async function robots(): Promise<MetadataRoute.Robots> {
  await connection();
  const base = publicBaseUrl();
  return {
    rules: {
      userAgent: "*",
      allow: "/",
      disallow: PRIVATE,
    },
    ...(base ? { sitemap: new URL("/sitemap.xml", base).toString() } : {}),
  };
}
