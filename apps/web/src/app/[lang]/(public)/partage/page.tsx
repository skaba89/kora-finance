import type { Metadata } from "next";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { getDictionary } from "@/lib/i18n/server";

import { ShareViewer } from "./share-viewer";

export async function generateMetadata(): Promise<Metadata> {
  const { locale } = await getDictionary();
  return {
    title: locale === "en" ? "Shared funding pack" : "Dossier de financement partagé",
    robots: { index: false, follow: false },
  };
}

/**
 * Consultation d'un dossier de financement par son destinataire (banque, IMF),
 * sans compte Kora. Le jeton est lu dans le fragment par le navigateur.
 */
export default async function SharePage() {
  const { locale } = await getDictionary();
  const english = locale === "en";
  return (
    <Card>
      <CardHeader>
        <CardTitle>
          <h1 className="text-xl">{english ? "Shared funding pack" : "Dossier de financement partagé"}</h1>
        </CardTitle>
      </CardHeader>
      <CardContent>
        <ShareViewer english={english} />
      </CardContent>
    </Card>
  );
}
