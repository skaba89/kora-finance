import Link from "next/link";
import { notFound } from "next/navigation";
import { ImportAssistant } from "@/components/ledger/import-assistant";
import { ImportMappingRuns } from "@/components/ledger/import-mapping-runs";
import { ImportPrecheck } from "@/components/ledger/import-precheck";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import {
  deleteProfileAction,
  depositSourceAction,
  inspectSourceAction,
  saveProfileAction,
  simulateSourceAction,
  stageMappingAction,
} from "@/lib/actions/import-assistant";
import {
  cancelImportAction,
  confirmImportAction,
  loadMoreIssuesAction,
  precheckImportAction,
  readImportJobAction,
  readImportReportAction,
  startImportJobAction,
} from "@/lib/actions/imports";
import { can, getActiveAccounts, getCompany, getFiscalYears, getImportMappingRuns, getImportProfiles, getJournals } from "@/lib/dal";
import { formatDate } from "@/lib/format";
import { getDictionary } from "@/lib/i18n/server";
import { imputableAccounts } from "@/lib/import-mapping";
import { cn } from "@/lib/utils";

export default async function ImportPage({ params, searchParams }: PageProps<"/[lang]/dossiers/[companyId]/ecritures/importer">) {
  const { companyId } = await params;
  const [{ t, locale }, company, query] = await Promise.all([getDictionary(), getCompany(companyId), searchParams]);
  if (!can(company, "entries:write") || company.company.currency !== "GNF") notFound();
  const assistant = query.mode === "assistant";
  const path = `/dossiers/${companyId}/ecritures/importer`;
  const modes = [
    { href: path, label: t.imports.modeStandard, active: !assistant },
    { href: `${path}?mode=assistant`, label: t.imports.modeAssistant, active: assistant },
  ];
  return <>
    <PageHeader title={t.imports.title} subtitle={t.imports.subtitle} actions={<Button asChild variant="outline"><Link href={`/dossiers/${companyId}/ecritures`}>{t.entries.title}</Link></Button>} />
    <nav aria-label={t.imports.modeLabel} className="mb-4 flex flex-wrap gap-2">
      {modes.map(({ href, label, active }) => (
        <Link
          key={href}
          href={href}
          aria-current={active ? "page" : undefined}
          className={cn("flex min-h-11 items-center rounded-lg border px-4 text-sm", active ? "border-primary font-semibold" : "text-muted-foreground")}
        >
          {label}
        </Link>
      ))}
    </nav>
    {assistant ? <Assistant companyId={companyId} /> : <ImportPrecheck
      action={precheckImportAction.bind(null, companyId)}
      readJob={readImportJobAction.bind(null, companyId)}
      readReport={readImportReportAction.bind(null, companyId)}
      startJob={startImportJobAction.bind(null, companyId)}
      loadMore={loadMoreIssuesAction.bind(null, companyId)}
      cancel={cancelImportAction.bind(null, companyId)}
      companyId={companyId}
      canPost={can(company, "entries:post")}
      labels={t.imports}
      locale={locale}
    />}
  </>;
}

/** Les référentiels du dossier ne sont lus que pour l'assistant. */
async function Assistant({ companyId }: { companyId: string }) {
  const [{ t, locale }, accounts, journals, years, profiles, runs] = await Promise.all([
    getDictionary(),
    getActiveAccounts(companyId),
    getJournals(companyId),
    getFiscalYears(companyId),
    getImportProfiles(companyId),
    getImportMappingRuns(companyId),
  ]);
  return <>
    <ImportAssistant
      actions={{
        deposit: depositSourceAction.bind(null, companyId),
        inspect: inspectSourceAction.bind(null, companyId),
        simulate: simulateSourceAction.bind(null, companyId),
        stage: stageMappingAction.bind(null, companyId),
        saveProfile: saveProfileAction.bind(null, companyId),
        deleteProfile: deleteProfileAction.bind(null, companyId),
        confirm: confirmImportAction.bind(null, companyId),
        cancel: cancelImportAction.bind(null, companyId),
      }}
      accounts={imputableAccounts(accounts).map(({ number, label }) => ({ number, label }))}
      journals={journals.filter((journal) => journal.is_active).map(({ code, label, kind }) => ({ code, label, opening: kind === "A_NOUVEAUX" }))}
      years={years.filter((year) => year.status === "OPEN").map((year) => ({ id: year.id, label: `${formatDate(year.start_date, locale)} – ${formatDate(year.end_date, locale)}` }))}
      profiles={profiles}
      companyId={companyId}
      labels={t.imports}
      locale={locale}
    />
    <ImportMappingRuns runs={runs} labels={t.imports} locale={locale} />
  </>;
}
