import Link from "next/link";
import { Download } from "lucide-react";

import { ActionForm } from "@/components/forms/action-form";
import { Button } from "@/components/ui/button";
import { requestExportJobAction } from "@/lib/actions/export-jobs";
import { isBackgroundKind } from "@/lib/export-jobs";
import { type ExportKind, exportHref } from "@/lib/exports";
import { getDictionary } from "@/lib/i18n/server";

/**
 * Boutons de téléchargement PDF / Excel (liens simples : fonctionnent sans JavaScript).
 * Pour les exports comptables lourds, un formulaire propose aussi de préparer le
 * fichier en arrière-plan (L16b) ; le téléchargement immédiat reste disponible.
 */
export async function ExportLinks({
  companyId,
  kind,
  fiscalYearId,
  dateFrom,
  dateTo,
  accountId,
  label,
}: {
  companyId: string;
  kind: ExportKind;
  fiscalYearId: string;
  dateFrom?: string;
  dateTo?: string;
  accountId?: string;
  label: string;
}) {
  const params = { fiscalYearId, dateFrom, dateTo, accountId };
  const links = (
    <div className="flex flex-wrap items-center gap-2" role="group" aria-label={label}>
      {(["pdf", "xlsx"] as const).map((format) => (
        <Button key={format} asChild variant="outline" size="sm">
          <a href={exportHref(companyId, kind, format, params)} download>
            <Download aria-hidden className="size-4" />
            {format === "pdf" ? "PDF" : "Excel"}
          </a>
        </Button>
      ))}
    </div>
  );
  if (!isBackgroundKind(kind)) return links;
  const { t } = await getDictionary();
  const d = t.exportJobs;
  return (
    <div className="flex flex-wrap items-start gap-3">
      {links}
      <ActionForm
        action={requestExportJobAction.bind(null, companyId)}
        submitLabel={d.prepare}
        pendingLabel={d.preparing}
        variant="secondary"
        className="flex-row flex-wrap items-center gap-2"
      >
        <input type="hidden" name="kind" value={kind} />
        <input type="hidden" name="fiscal_year_id" value={fiscalYearId} />
        <input type="hidden" name="date_from" value={dateFrom ?? ""} />
        <input type="hidden" name="date_to" value={dateTo ?? ""} />
        <input type="hidden" name="account_id" value={accountId ?? ""} />
        <label className="flex items-center gap-2 text-sm">
          <span className="sr-only">{d.format}</span>
          <select name="format" defaultValue="xlsx" aria-label={d.format} className="bg-background min-h-9 rounded-md border px-2 text-sm">
            <option value="xlsx">Excel</option>
            <option value="pdf">PDF</option>
          </select>
        </label>
      </ActionForm>
      <Link href={`/dossiers/${companyId}/exports-prepares`} className="text-primary self-center text-sm underline-offset-4 hover:underline">
        {d.seeJobs}
      </Link>
    </div>
  );
}
