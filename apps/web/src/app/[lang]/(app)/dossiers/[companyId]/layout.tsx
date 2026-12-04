import { Suspense } from "react";

import { CompanyNavigation } from "@/components/company-navigation";
import { CompanySwitcher } from "@/components/company-switcher";
import { companyNavigation } from "@/lib/company-navigation";
import { PageSkeleton } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { can, getCompany, getCompanies, getModuleCapabilities } from "@/lib/dal";
import { getDictionary } from "@/lib/i18n/server";

type Params = LayoutProps<"/[lang]/dossiers/[companyId]">["params"];

async function CompanyNav({ params }: { params: Params }) {
  const { companyId } = await params;
  const [{ t }, company, capabilities] = await Promise.all([
    getDictionary(), getCompany(companyId), getModuleCapabilities(companyId),
  ]);
  const base = `/dossiers/${companyId}`;
  const groups = companyNavigation(base, t.nav, permission => can(company, permission), capabilities);
  return (
    <CompanyNavigation groups={groups} labels={t.nav} header={
      <div className="flex min-h-11 min-w-0 items-center gap-2 px-1 md:mb-3 md:block md:min-h-0 md:px-3">
        <p className="truncate font-semibold leading-tight">{company.company.legal_name}</p>
        <Badge variant="secondary" className="md:mt-1">
          {t.roles[company.role]}
        </Badge>
      </div>
    } />
  );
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
        <Suspense fallback={<PageSkeleton />}>{children}</Suspense>
      </main>
    </div>
  );
}
