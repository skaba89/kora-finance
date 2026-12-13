import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { ScopeUsageCard } from "@/components/commercial/scope-usage-card";
import { UsageTile } from "@/components/commercial/usage-tile";
import { PageHeader } from "@/components/page-header";
import { administers, getCompany, getCompanyUsage } from "@/lib/dal";
import { getDictionary } from "@/lib/i18n/server";

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getDictionary();
  return { title: t.usage.title };
}

export default async function CompanyUsagePage({
  params,
}: PageProps<"/[lang]/dossiers/[companyId]/parametres/abonnement">) {
  const { companyId } = await params;
  const [{ t, locale }, company] = await Promise.all([getDictionary(), getCompany(companyId)]);
  if (!administers(company)) notFound();
  const usage = await getCompanyUsage(companyId);
  return (
    <>
      <PageHeader title={t.usage.title} subtitle={t.usage.subtitle} />
      <section aria-labelledby="usage-dossier" className="mb-6 max-w-sm">
        <h2 id="usage-dossier" className="mb-2 text-base font-semibold">{t.usage.companyTitle}</h2>
        <UsageTile label={t.usage.collaborators} usage={usage.collaborators} t={t.usage}
          hint={t.usage.collaboratorsHint} />
      </section>
      {usage.scope ? (
        <ScopeUsageCard scope={usage.scope} mode={usage.mode} t={t.usage} locale={locale} />
      ) : (
        <p className="text-muted-foreground text-sm">{t.usage.noScope}</p>
      )}
    </>
  );
}
