import type { Metadata } from "next";
import { connection } from "next/server";
import { Suspense } from "react";

import { DemoForm } from "@/components/landing/demo-form";
import { LandingPage } from "@/components/landing/landing-page";
import { LocaleSwitcher } from "@/components/locale-switcher";
import { SkipLink } from "@/components/skip-link";
import { ThemeSelector } from "@/components/theme-preference";
import { getDictionary } from "@/lib/i18n/server";
import { LANDING, publicBaseUrl } from "@/lib/landing";

/**
 * Page publique (L15). Les visiteurs connectés sont redirigés vers leurs dossiers par
 * le proxy ; cette page ne lit ni session ni donnée : la coquille reste statique.
 */
export async function generateMetadata(): Promise<Metadata> {
  const { locale } = await getDictionary();
  const content = LANDING[locale];
  // URL publique lue à l'exécution (variable d'environnement du conteneur, pas du build).
  await connection();
  const base = publicBaseUrl();
  return {
    title: { absolute: content.meta.title },
    description: content.meta.description,
    ...(base
      ? {
          metadataBase: base,
          alternates: { canonical: `/${locale}`, languages: { fr: "/fr", en: "/en", "x-default": "/" } },
        }
      : {}),
    openGraph: {
      type: "website",
      siteName: "Kora Finance",
      title: content.meta.title,
      description: content.meta.description,
      locale: locale === "fr" ? "fr_GN" : "en_US",
      ...(base ? { images: [{ url: "/brand/kfg-officiel.webp", width: 1774, height: 887, alt: "Kora Finance" }] } : {}),
    },
  };
}

async function RuntimeMarker() {
  await connection();
  return null;
}

export default async function Home() {
  const { t, locale } = await getDictionary();
  return (
    <>
      <SkipLink label={t.common.skipToContent} />
      <LandingPage
        content={LANDING[locale]}
        languageControl={<LocaleSwitcher current={locale} label={t.nav.language} variant="segmented" />}
        themeControl={<ThemeSelector labels={t.theme} variant="pill" />}
        demoForm={<DemoForm content={LANDING[locale]} locale={locale} />}
      />
      {/* Métadonnées dépendantes de l'exécution : la page elle-même reste prérendue. */}
      <Suspense>
        <RuntimeMarker />
      </Suspense>
    </>
  );
}
