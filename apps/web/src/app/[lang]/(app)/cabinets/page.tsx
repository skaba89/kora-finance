import type { Metadata } from "next";
import Link from "next/link";

import { PageHeader } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { getFirms } from "@/lib/dal";
import { getDictionary } from "@/lib/i18n/server";

export const metadata: Metadata = { title: "Mes cabinets comptables" };

export default async function FirmsPage() {
  const [{ t }, firms] = await Promise.all([getDictionary(), getFirms()]);
  return (
    <main id="main-content" tabIndex={-1}>
      <PageHeader
        title={t.cabinets.listTitle}
        subtitle={t.cabinets.listSubtitle}
        actions={
          <Button asChild>
            <Link href="/cabinets/nouveau">{t.cabinets.newFirm}</Link>
          </Button>
        }
      />
      {firms.length === 0 ? (
        <div className="rounded-lg border border-dashed p-8 text-center">
          <p className="font-medium">{t.cabinets.empty}</p>
          <p className="text-muted-foreground mt-2 text-sm">{t.cabinets.emptyHint}</p>
          <div className="mt-4 flex flex-wrap justify-center gap-3">
            <Button asChild variant="outline">
              <Link href="/cabinets/nouveau">{t.cabinets.newFirm}</Link>
            </Button>
            <Link href="/dossiers" className="text-primary inline-block underline">
              {t.cabinets.backToCompanies}
            </Link>
          </div>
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
                        {firm.role === "CABINET_ADMIN"
                          ? t.cabinets.roleAdmin
                          : t.cabinets.roleCollaborator}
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
