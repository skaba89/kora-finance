import type { MetadataRoute } from "next";
import { connection } from "next/server";

import { publicBaseUrl } from "@/lib/landing";

/** Pages publiques FR/EN ; vide si l'URL publique n'est pas configurée. */
export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  await connection();
  const base = publicBaseUrl();
  if (!base) return [];
  const url = (path: string) => new URL(path, base).toString();
  return [
    {
      url: url("/fr"),
      changeFrequency: "monthly",
      priority: 1,
      alternates: { languages: { fr: url("/fr"), en: url("/en") } },
    },
    {
      url: url("/en"),
      changeFrequency: "monthly",
      priority: 0.9,
      alternates: { languages: { fr: url("/fr"), en: url("/en") } },
    },
  ];
}
