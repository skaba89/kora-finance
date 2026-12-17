import { connection } from "next/server";
import { notFound } from "next/navigation";
import { Download } from "lucide-react";

import { AutoRefresh } from "@/components/exports/auto-refresh";
import { PageHeader } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { can, getCompany, getExportJobs } from "@/lib/dal";
import { type ExportJobStatus, formatSize, hasActiveJob, isDownloadable } from "@/lib/export-jobs";
import { formatDate } from "@/lib/format";
import { getDictionary } from "@/lib/i18n/server";

const TONES: Record<ExportJobStatus, string> = {
  queued: "border-slate-300 bg-slate-50 text-slate-800 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200",
  running: "border-sky-300 bg-sky-50 text-sky-900 dark:border-sky-800 dark:bg-sky-950 dark:text-sky-200",
  succeeded: "border-emerald-300 bg-emerald-50 text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950 dark:text-emerald-200",
  failed: "border-red-300 bg-red-50 text-red-800 dark:border-red-800 dark:bg-red-950 dark:text-red-200",
  expired: "border-slate-300 bg-slate-50 text-slate-600 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-400",
};

/** Exports préparés en tâche de fond (L16b) : suivi, téléchargement, historique. */
export default async function PreparedExportsPage({ params }: PageProps<"/[lang]/dossiers/[companyId]/exports-prepares">) {
  const { companyId } = await params;
  await connection();
  const [company, { t, locale }] = await Promise.all([getCompany(companyId), getDictionary()]);
  if (!can(company, "entries:read")) notFound();
  const jobs = await getExportJobs(companyId);
  const d = t.exportJobs;
  const english = locale === "en";
  const now = new Date();
  const dateTime = (value: string) =>
    new Intl.DateTimeFormat(english ? "en-GB" : "fr-FR", { dateStyle: "short", timeStyle: "short", timeZone: "UTC" }).format(new Date(value));

  return (
    <>
      <PageHeader title={d.title} subtitle={d.subtitle} />
      {hasActiveJob(jobs.items) ? <AutoRefresh message={d.autoRefresh} /> : null}
      {jobs.items.length === 0 ? (
        <p className="text-muted-foreground text-sm">{d.empty}</p>
      ) : (
        <ul className="grid gap-3" aria-label={d.title}>
          {jobs.items.map((job) => (
            <li
              key={job.id}
              data-export-job={job.kind}
              data-status={job.status}
              className="bg-card flex flex-col gap-2 rounded-lg border p-4 sm:flex-row sm:items-center sm:justify-between"
            >
              <div className="flex min-w-0 flex-col gap-1">
                <p className="font-medium">
                  {d.kinds[job.kind]} · {job.file_format === "pdf" ? "PDF" : "Excel"}
                </p>
                <p className="text-muted-foreground text-sm">
                  {d.period} : {formatDate(job.date_from)} – {formatDate(job.date_to)} · {d.requestedAt}{" "}
                  {dateTime(job.created_at)} (UTC)
                </p>
                {job.status === "succeeded" && job.rows !== null && job.size_bytes !== null ? (
                  <p className="text-muted-foreground text-sm break-all">
                    {job.filename} · {job.rows} {d.rows} · {formatSize(job.size_bytes, english)}
                    {job.expires_at ? ` · ${d.expiresAt} ${dateTime(job.expires_at)} (UTC)` : ""}
                  </p>
                ) : null}
                {job.status === "failed" && job.error_detail ? (
                  <p role="alert" className="text-sm text-red-700 dark:text-red-300">
                    {job.error_detail}
                  </p>
                ) : null}
                {job.status === "expired" ? <p className="text-muted-foreground text-sm">{d.expiredHint}</p> : null}
              </div>
              <div className="flex shrink-0 items-center gap-3">
                <Badge variant="outline" className={TONES[job.status]}>
                  {d.statuses[job.status]}
                </Badge>
                {isDownloadable(job, now) ? (
                  <Button asChild size="sm" variant="outline">
                    <a href={`/dossiers/${companyId}/exports-prepares/${job.id}/fichier`} download>
                      <Download aria-hidden className="size-4" />
                      {d.download}
                    </a>
                  </Button>
                ) : null}
              </div>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
