import type { Metadata } from "next";
import Link from "next/link";

import { PageHeader } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { getFirms } from "@/lib/dal";

export const metadata: Metadata = { title: "Mes cabinets comptables" };

export default async function FirmsPage() {
  const firms = await getFirms();
  return (
    <main id="main-content" tabIndex={-1}>
      <PageHeader
        title="Mes cabinets comptables"
        subtitle="Accédez aux dossiers autorisés de chaque cabinet."
      />
      {firms.length === 0 ? (
        <div className="rounded-lg border border-dashed p-8 text-center">
          <p className="font-medium">Aucun cabinet associé à ce compte.</p>
          <p className="text-muted-foreground mt-2 text-sm">
            Un administrateur de cabinet doit vous ajouter pour vous donner accès à ses dossiers.
          </p>
          <Link href="/dossiers" className="text-primary mt-4 inline-block underline">
            Retour à mes dossiers
          </Link>
        </div>
      ) : (
        <ul className="grid gap-3 sm:grid-cols-2">
          {firms.map((firm) => (
            <li key={firm.id}>
              <Link href={`/cabinets/${firm.id}`} className="block rounded-xl">
                <Card className="hover:border-teal-600 transition-colors">
                  <CardHeader>
                    <CardTitle className="text-base">{firm.name}</CardTitle>
                    <CardDescription>
                      <Badge variant="secondary">
                        {firm.role === "CABINET_ADMIN" ? "Administrateur" : "Collaborateur"}
                      </Badge>
                    </CardDescription>
                  </CardHeader>
                </Card>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </main>
  );
}
