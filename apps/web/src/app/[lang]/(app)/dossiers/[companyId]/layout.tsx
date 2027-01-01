import Link from "next/link";
import { Suspense } from "react";

import { CompanyNavigation } from "@/components/company-navigation";
import { CompanySwitcher } from "@/components/company-switcher";
import { FiscalYearBanner } from "@/components/fiscal-years/fiscal-year-banner";
import { LicenseBanner } from "@/components/licenses/license-banner";
import { companyNavigation } from "@/lib/company-navigation";
import { PageSkeleton } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { createProposedFiscalYearAction } from "@/lib/actions/companies";
import {
  administers, can, getCompany, getCompanies, getFiscalYearCoverage, getLicenseStanding, getModuleCapabilities,
} from "@/lib/dal";
import { fiscalYearBanner } from "@/lib/fiscal-year-banner";
import { getDictionary } from "@/lib/i18n/server";
import { licenseBannerMessage } from "@/lib/license-banner";

type Params = LayoutProps<"/[lang]/dossiers/[companyId]">["params"];

async function CompanyNav({ params }: { params: Params }) {
  const { companyId } = await params;
  const [{ t }, company, capabilities] = await Promise.all([
    getDictionary(), getCompany(companyId), getModuleCapabilities(companyId),
  ]);
  const base = `/dossiers/${companyId}`;
  const groups = companyNavigation(base, t.nav, permission =>
    permission === "company:administer" ? administers(company) : can(company, permission), capabilities);
  return (
    <CompanyNavigation groups={groups} labels={t.nav} header={
      <div className="flex min-h-11 min-w-0 items-center gap-2 px-1 md:mb-3 md:block md:min-h-0 md:px-3">
        <p className="truncate font-semibold leading-tight">{company.company.legal_name}</p>
        <Badge variant="secondary" className="md:mt-1">
          {t.roles[company.role]}
        </Badge>
        {company.company.archived_at ? (
          <Badge variant="outline" className="md:mt-1 md:ml-1">{t.archive.badge}</Badge>
        ) : null}
      </div>
    } />
  );
}

/** Rappel permanent : toutes les pages d'un dossier archivé sont en lecture seule. */
async function ArchivedBanner({ params }: { params: Params }) {
  const { companyId } = await params;
  const [{ t }, company] = await Promise.all([getDictionary(), getCompany(companyId)]);
  if (!company.company.archived_at) return null;
  return (
    <div role="note" className="mb-4 rounded-lg border border-amber-500/60 bg-amber-50 px-4 py-3 text-sm text-amber-950 dark:bg-amber-950/40 dark:text-amber-100">
      {t.archive.banner}{" "}
      {administers(company) ? (
        <Link href={`/dossiers/${companyId}/parametres/entreprise`} className="font-medium underline underline-offset-4">
          {t.archive.bannerLink}
        </Link>
      ) : null}
    </div>
  );
}

/** D2-b : échéance de licence (essai, fin proche, expirée, suspendue). Le serveur décide
 * de l'affichage ; aucune fonction n'est coupée. */
async function LicenseStandingBanner({ params }: { params: Params }) {
  const { companyId } = await params;
  const [{ t, locale }, standing] = await Promise.all([getDictionary(), getLicenseStanding(companyId)]);
  const message = licenseBannerMessage(standing, t.licenseBanner, locale);
  if (message === null) return null;
  return <LicenseBanner companyId={companyId} message={message}
    reassurance={t.licenseBanner.reassurance} dismissLabel={t.licenseBanner.dismiss} />;
}

/** Alerte de fin d'exercice : sans exercice couvrant aujourd'hui, aucune pièce datée du
 * jour ne peut être enregistrée. Création en un clic pour `fiscal_years:manage`. */
async function FiscalYearCoverageBanner({ params }: { params: Params }) {
  const { companyId } = await params;
  const [{ t, locale }, company, coverage] = await Promise.all([
    getDictionary(), getCompany(companyId), getFiscalYearCoverage(companyId),
  ]);
  const content = fiscalYearBanner(coverage, t.fiscalYearBanner, locale);
  if (content === null || company.company.archived_at) return null;
  const action = can(company, "fiscal_years:manage")
    ? createProposedFiscalYearAction.bind(null, companyId, coverage.proposed_start, coverage.proposed_end)
    : null;
  return <FiscalYearBanner content={content} action={action} askManager={t.fiscalYearBanner.askManager}
    keepOpen={t.fiscalYearBanner.keepOpen} pendingLabel={t.common.pending} />;
}

async function CompanySwitcherSlot({ params }: { params: Params }) {
  const { companyId } = await params;
  const [{ t }, companies] = await Promise.all([getDictionary(), getCompanies()]);
  if (!companies.some(({ company }) => company.id === companyId)) return null;
  return <CompanySwitcher key={companyId} currentId={companyId} label={t.nav.switchCompany}
    openLabel={t.nav.openSelectedCompany} pendingLabel={t.common.pending}
    companies={companies.map(({ company, role }) => ({ id: company.id, name: company.legal_name, role: t.roles[role] }))} />;
}

export default function CompanyLayout({ children, params }: LayoutProps<"/[lang]/dossiers/[companyId]">) {
  return (
    <div className="flex flex-1 flex-col gap-3 md:flex-row md:gap-6">
      <aside className="company-sidebar min-w-0 md:w-60 md:shrink-0 md:self-start md:rounded-xl md:border md:bg-sidebar md:p-3">
        <Suspense fallback={<div className="bg-muted h-64 animate-pulse rounded" />}>
          <CompanyNav params={params} />
        </Suspense>
      </aside>
      <main id="main-content" tabIndex={-1} className="min-w-0 flex-1">
        <div className="mb-3 min-w-0 md:mb-4">
          <Suspense fallback={<div className="bg-muted h-11 w-full max-w-96 animate-pulse rounded-lg" />}>
            <CompanySwitcherSlot params={params} />
          </Suspense>
        </div>
        <Suspense fallback={null}>
          <ArchivedBanner params={params} />
        </Suspense>
        <Suspense fallback={null}>
          <FiscalYearCoverageBanner params={params} />
        </Suspense>
        <Suspense fallback={null}>
          <LicenseStandingBanner params={params} />
        </Suspense>
        <Suspense fallback={<PageSkeleton />}>{children}</Suspense>
      </main>
    </div>
  );
}
