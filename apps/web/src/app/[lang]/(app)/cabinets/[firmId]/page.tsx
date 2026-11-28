import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { PageHeader } from "@/components/page-header";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { getFirmPortfolio, getFirms } from "@/lib/dal";

export const metadata: Metadata = { title: "Portefeuille cabinet" };

export default async function FirmPortfolioPage({
  params,
}: PageProps<"/[lang]/cabinets/[firmId]">) {
  const { firmId } = await params;
  const firms = await getFirms();
  const firm = firms.find((item) => item.id === firmId);
  if (!firm) notFound();

  const companies = await getFirmPortfolio(firmId);
  return (
    <main id="main-content" tabIndex={-1}>
      <nav aria-label="Navigation des cabinets" className="mb-4 text-sm">
        <Link href="/cabinets" className="text-primary underline">
          Tous mes cabinets
        </Link>
      </nav>
      <PageHeader
        title={firm.name}
        subtitle={
          firm.role === "CABINET_ADMIN"
            ? "Tous les dossiers clients rattachés à ce cabinet."
            : "Uniquement les dossiers qui vous ont été affectés."
        }
      />
      {firm.role === "CABINET_ADMIN" ? (
        <Link
          href={`/cabinets/${firmId}/affectations`}
          className="text-primary mb-6 inline-block text-sm font-medium underline"
        >
          Gérer les affectations des collaborateurs
        </Link>
      ) : null}
      {firm.role === "CABINET_ADMIN" ? (
        <Link
          href={`/cabinets/${firmId}/membres`}
          className="text-primary mb-6 ml-4 inline-block text-sm font-medium underline"
        >
          Gérer les membres du cabinet
        </Link>
      ) : null}
      {companies.length === 0 ? (
        <p className="rounded-lg border border-dashed p-8 text-center text-sm">
          Aucun dossier client accessible pour le moment.
        </p>
      ) : (
        <ul className="grid gap-3 sm:grid-cols-2">
          {companies.map((company) => (
            <li key={company.id}>
              <Link href={`/dossiers/${company.id}`} className="block rounded-xl">
                <Card className="hover:border-teal-600 transition-colors">
                  <CardHeader>
                    <CardTitle className="text-base">{company.legal_name}</CardTitle>
                    <CardDescription>
                      {[company.trade_name, company.city, company.currency]
                        .filter(Boolean)
                        .join(" · ")}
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
