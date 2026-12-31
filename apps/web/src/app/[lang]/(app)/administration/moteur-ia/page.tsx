import { connection } from "next/server";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { AiEngineAvailabilityView } from "@/components/admin/ai-engine-availability";
import { PlatformMfaNotice } from "@/components/admin/platform-mfa-notice";
import { PageHeader, PageSkeleton } from "@/components/page-header";
import { api, readOrForbidden } from "@/lib/api/server";
import { getCurrentUser } from "@/lib/dal";
import { getDictionary } from "@/lib/i18n/server";

async function AiEngineMonitoring() {
  await connection();
  const [user, { locale }] = await Promise.all([getCurrentUser(), getDictionary()]);
  if (!user.is_platform_admin) notFound();
  const en = locale === "en";
  const title = en ? "AI engine availability" : "Disponibilité du moteur IA";
  const data = await readOrForbidden((await api()).GET("/api/v1/platform/ai-engine/availability"));
  if (data === null) {
    return (
      <main id="main-content" tabIndex={-1}>
        <PageHeader title={title} />
        <PlatformMfaNotice refused locale={locale} />
      </main>
    );
  }
  return (
    <main id="main-content" tabIndex={-1}>
      <PageHeader
        title={title}
        subtitle={en
          ? "Seen by Kora: regular probes of the AI gateway, outages notified to platform administrators."
          : "Vue par Kora : sondes régulières de la passerelle IA, pannes notifiées aux administrateurs plateforme."}
      />
      <AiEngineAvailabilityView data={data} locale={locale} now={new Date()} />
    </main>
  );
}

export default function AiEngineMonitoringPage() {
  return <Suspense fallback={<PageSkeleton />}><AiEngineMonitoring /></Suspense>;
}
