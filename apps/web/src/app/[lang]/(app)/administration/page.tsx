import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { PlatformMfaNotice } from "@/components/admin/platform-mfa-notice";
import { PageHeader, PageSkeleton } from "@/components/page-header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api, readOrForbidden } from "@/lib/api/server";
import { getCurrentUser } from "@/lib/dal";
import { getDictionary } from "@/lib/i18n/server";

async function PlatformDashboard() {
  const [user, { locale }] = await Promise.all([getCurrentUser(), getDictionary()]);
  if (!user.is_platform_admin) notFound();
  const label = (fr: string, en: string) => locale === "en" ? en : fr;
  const client = await api();
  const page = await readOrForbidden(client.GET("/api/v1/platform/module-clients", {
    params: { query: { limit: 1, offset: 0 } },
  }));
  if (page === null) {
    return (
      <main id="main-content" tabIndex={-1}>
        <PageHeader title={label("Administration Kora Finance", "Kora Finance administration")} />
        <PlatformMfaNotice refused locale={locale} />
      </main>
    );
  }
  return (
    <main id="main-content" tabIndex={-1}>
      <PageHeader title={label("Administration Kora Finance", "Kora Finance administration")}
        subtitle={label("Pilotez les dossiers et leurs fonctionnalités.", "Manage companies and their features.")} />
      {user.mfa_enabled ? null : <PlatformMfaNotice refused={false} locale={locale} />}
      <div className="grid gap-4 sm:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>{label("Dossiers clients", "Client companies")}</CardTitle></CardHeader>
          <CardContent className="space-y-2">
            <p className="text-3xl font-semibold tabular-nums">{page.total.toLocaleString(locale)}</p>
            <p className="text-muted-foreground text-sm">{label("Total des dossiers enregistrés sur la plateforme.", "Total companies registered on the platform.")}</p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>{label("Modules", "Modules")}</CardTitle></CardHeader>
          <CardContent className="space-y-3">
            <p className="text-muted-foreground text-sm">{label("Consultez et configurez les capacités disponibles par dossier.", "View and configure available capabilities for each company.")}</p>
            <Link href="/administration/modules" className="text-primary font-medium underline underline-offset-4">
              {label("Gérer les modules", "Manage modules")}
            </Link>
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>{label("Licences commerciales", "Commercial licenses")}</CardTitle></CardHeader>
          <CardContent className="space-y-3">
            <p className="text-muted-foreground text-sm">{label("Consultez les licences et leur état sans modifier les abonnements.", "View licenses and their status without changing subscriptions.")}</p>
            <Link href="/administration/licences" className="text-primary font-medium underline underline-offset-4">
              {label("Consulter les licences", "View licenses")}
            </Link>
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>{label("Abonnements et quotas", "Subscriptions and quotas")}</CardTitle></CardHeader>
          <CardContent className="space-y-3">
            <p className="text-muted-foreground text-sm">{label("Périmètres des cabinets et des entreprises, dossiers rattachés, consommation et dépassements.", "Firm and company scopes, attached companies, usage and overruns.")}</p>
            <Link href="/administration/abonnements" className="text-primary font-medium underline underline-offset-4">
              {label("Gérer les abonnements", "Manage subscriptions")}
            </Link>
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>{label("Facturation des abonnements", "Subscription billing")}</CardTitle></CardHeader>
          <CardContent className="space-y-3">
            <p className="text-muted-foreground text-sm">{label("Factures, paiements saisis, reçus, impayés et MRR, sans paiement en ligne.", "Invoices, recorded payments, receipts, overdue and MRR, with no online payment.")}</p>
            <Link href="/administration/facturation" className="text-primary font-medium underline underline-offset-4">
              {label("Suivre la facturation", "Track billing")}
            </Link>
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>{label("Demandes de démonstration", "Demo requests")}</CardTitle></CardHeader>
          <CardContent className="space-y-3">
            <p className="text-muted-foreground text-sm">{label("Suivez les prospects reçus par le formulaire de la page d’accueil.", "Follow up prospects received through the home page form.")}</p>
            <Link href="/administration/prospects" className="text-primary font-medium underline underline-offset-4">
              {label("Suivre les demandes", "Follow up requests")}
            </Link>
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>{label("Moteur IA", "AI engine")}</CardTitle></CardHeader>
          <CardContent className="space-y-3">
            <p className="text-muted-foreground text-sm">{label("Disponibilité de la passerelle IA vue par Kora, pannes et alertes envoyées.", "AI gateway availability seen by Kora, outages and alerts sent.")}</p>
            <Link href="/administration/moteur-ia" className="text-primary font-medium underline underline-offset-4">
              {label("Voir la disponibilité", "View availability")}
            </Link>
          </CardContent>
        </Card>
      </div>
    </main>
  );
}

export default function AdministrationPage() {
  return <Suspense fallback={<PageSkeleton />}><PlatformDashboard /></Suspense>;
}
