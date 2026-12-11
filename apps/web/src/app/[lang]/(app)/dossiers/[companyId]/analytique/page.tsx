import Link from "next/link";
import { notFound } from "next/navigation";
import { ListChecks, Split, TriangleAlert } from "lucide-react";

import { ActionForm } from "@/components/forms/action-form";
import { Field } from "@/components/forms/field";
import { KpiCard } from "@/components/kpi-card";
import { ExportLinks } from "@/components/ledger/export-links";
import { PageHeader } from "@/components/page-header";
import { DataTable } from "@/components/data-table";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { allocateLineAction, correctAllocationAction, createAxisAction, createCenterAction } from "@/lib/actions/analytics";
import { api, read } from "@/lib/api/server";
import { can, getCompany, getFiscalYears, getModuleCapabilities } from "@/lib/dal";
import { formatDate, formatMoney } from "@/lib/format";
import { getDictionary } from "@/lib/i18n/server";
import { pickFiscalYear } from "@/lib/periods";

const PAGE = 50;

export default async function AnalyticsPage({ params, searchParams }: PageProps<"/[lang]/dossiers/[companyId]/analytique">) {
  const { companyId } = await params;
  const query = await searchParams;
  const [company, { locale }, capabilities] = await Promise.all([getCompany(companyId), getDictionary(), getModuleCapabilities(companyId)]);
  const enabled = capabilities.some(c => c.module === "analytics" && c.configured_status === "enabled");
  if (!can(company, "entries:read") || !can(company, "fiscal_years:read") || !enabled) notFound();
  const tr = (fr: string, en: string) => (locale === "en" ? en : fr);
  const title = tr("Comptabilité analytique", "Cost accounting");
  const years = await getFiscalYears(companyId);
  const year = pickFiscalYear(years, typeof query.exercice === "string" ? query.exercice : undefined, new Date().toISOString().slice(0, 10));
  if (!year) return <><PageHeader title={title} /><p>{tr("Aucun exercice disponible.", "No fiscal year available.")}</p></>;

  const pendingOnly = query.filtre === "a-ventiler";
  const offset = Math.max(0, Number.parseInt(typeof query.debut === "string" ? query.debut : "0", 10) || 0);
  const client = await api();
  const path = { company_id: companyId };
  const [centers, axes, totals, lines, pending] = await Promise.all([
    read(client.GET("/api/v1/companies/{company_id}/analytics/centers", { params: { path, query: { limit: 200 } } })),
    read(client.GET("/api/v1/companies/{company_id}/analytics/axes", { params: { path, query: { limit: 200 } } })),
    read(client.GET("/api/v1/companies/{company_id}/analytics/totals", { params: { path, query: { fiscal_year_id: year.id } } })),
    read(client.GET("/api/v1/companies/{company_id}/analytics/lines", { params: { path, query: { fiscal_year_id: year.id, pending_only: pendingOnly, limit: PAGE, offset } } })),
    read(client.GET("/api/v1/companies/{company_id}/analytics/lines", { params: { path, query: { fiscal_year_id: year.id, pending_only: true, limit: 1 } } })),
  ]);
  const currency = company.company.currency;
  const money = (amount: string) => formatMoney(BigInt(amount), currency, locale);
  const writable = can(company, "entries:write");
  const english = locale === "en";
  const base = `/dossiers/${companyId}/analytique`;
  const href = (changes: Record<string, string | undefined>) => {
    const values = new URLSearchParams({ exercice: year.id, ...(pendingOnly ? { filtre: "a-ventiler" } : {}) });
    for (const [key, value] of Object.entries(changes)) {
      if (value === undefined) values.delete(key);
      else values.set(key, value);
    }
    return `${base}?${values.toString()}`;
  };
  const allocated = Math.max(0, lines.total - pending.total);
  const coverage = !pendingOnly && lines.total > 0 ? Math.min(100, Math.floor(allocated * 100 / lines.total)) : null;

  return (
    <>
      <PageHeader
        title={title}
        subtitle={tr("Ventilation des charges et produits validés par centre, sans modification du grand livre", "Allocation of posted expenses and income to cost centres, with no change to the general ledger")}
      />
      <form className="mb-4 flex flex-wrap items-end gap-3" method="get">
        <label className="grid gap-1 text-sm">
          {tr("Exercice", "Fiscal year")}
          <select name="exercice" defaultValue={year.id} className="bg-background min-h-11 rounded-lg border px-3 text-base">
            {years.map(item => <option key={item.id} value={item.id}>{item.start_date} — {item.end_date}</option>)}
          </select>
        </label>
        <button className="bg-primary text-primary-foreground min-h-11 rounded-lg px-4" type="submit">{tr("Afficher", "Show")}</button>
      </form>

      <section className="grid gap-3 sm:grid-cols-3" aria-label={tr("Synthèse analytique", "Cost accounting summary")}>
        <KpiCard label={tr("Centres analytiques", "Cost centres")} value={String(centers.items.length)} icon={Split} />
        {!pendingOnly && <KpiCard label={tr("Lignes ventilées", "Allocated lines")} value={String(allocated)} hint={tr(`sur ${lines.total} lignes de charges et produits`, `out of ${lines.total} expense and income lines`)} icon={ListChecks} primary />}
        <KpiCard label={tr("Lignes à ventiler", "Lines to allocate")} value={String(pending.total)} icon={TriangleAlert} />
      </section>

      {coverage !== null && (
        <section className="mt-4 rounded-xl border p-4" aria-label={tr("Couverture analytique", "Allocation coverage")}>
          <div className="flex items-center justify-between gap-2 text-sm">
            <h2 className="font-semibold">{tr("Couverture des lignes", "Line allocation coverage")}</h2>
            <span className="font-medium tabular-nums">{coverage}%</span>
          </div>
          <progress className="mt-2 h-3 w-full accent-primary" value={coverage} max={100} aria-label={tr("Taux de ventilation", "Allocation rate")} />
          <p className="text-muted-foreground mt-2 text-xs">{tr("Indicateur en nombre de lignes, pas en montant.", "Based on number of lines, not monetary amounts.")}</p>
          {pending.total > 0 && <Link className="text-primary mt-2 inline-block text-sm underline" href={href({ filtre: "a-ventiler", debut: undefined })}>{tr("Traiter les lignes restantes", "Review remaining lines")}</Link>}
        </section>
      )}
      <section className="mt-6" aria-labelledby="totaux">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 id="totaux" className="text-lg font-semibold">{tr("Totaux par centre", "Totals by cost centre")}</h2>
          {totals.length > 0 && <ExportLinks companyId={companyId} kind="analytique" fiscalYearId={year.id} label={tr("Exporter les totaux analytiques", "Export cost centre totals")} />}
        </div>
        <p className="text-muted-foreground mb-3 text-sm">{tr("Solde débit moins crédit des seules lignes ventilées : une charge est positive, un produit négatif. Ce n'est pas un résultat exhaustif tant que des lignes restent à ventiler.", "Debit minus credit of allocated lines only: an expense is positive, income negative. Not a complete result while lines remain unallocated.")}</p>
        {totals.length === 0 ? (
          <p role="status" className="text-muted-foreground">{tr("Aucune ventilation sur cet exercice.", "No allocation in this fiscal year.")}</p>
        ) : (
          <DataTable label={tr("Totaux par centre", "Totals by cost centre")}>
            <thead><tr><th scope="col">{tr("Code", "Code")}</th><th scope="col">{tr("Centre", "Cost centre")}</th><th scope="col" className="text-right">{tr("Solde", "Balance")}</th></tr></thead>
            <tbody>
              {totals.map(row => (
                <tr key={row.center_id}><td>{row.code}</td><td>{row.label}</td><td className="text-right tabular-nums">{money(row.amount)}</td></tr>
              ))}
            </tbody>
          </DataTable>
        )}
      </section>

      <section className="mt-6 grid gap-4 lg:grid-cols-2" aria-labelledby="centres">
        <Card>
          <CardHeader><CardTitle id="centres">{tr("Centres analytiques", "Cost centres")}</CardTitle></CardHeader>
          <CardContent>
            {centers.items.length === 0 ? (
              <p role="status" className="text-muted-foreground">{tr("Aucun centre. Créez par exemple un centre par site, activité ou projet.", "No cost centre yet. Create one per site, activity or project, for example.")}</p>
            ) : (
              <ul className="divide-y">
                {centers.items.map(center => <li key={center.id} className="flex gap-3 py-2"><span className="font-mono text-sm">{center.code}</span><span>{center.label}</span></li>)}
              </ul>
            )}
          </CardContent>
        </Card>
        {writable && (
          <Card>
            <CardHeader><CardTitle>{tr("Créer un centre", "Create a cost centre")}</CardTitle></CardHeader>
            <CardContent>
              <ActionForm action={createCenterAction.bind(null, companyId, english)} submitLabel={tr("Créer le centre", "Create cost centre")} pendingLabel={tr("Enregistrement…", "Saving…")} resetOnSuccess>
                <div className="grid gap-4 sm:grid-cols-2">
                  <Field name="code" label={tr("Code", "Code")} required maxLength={64} placeholder="SITE-KALOUM" />
                  <Field name="label" label={tr("Libellé", "Name")} required maxLength={200} />
                </div>
              </ActionForm>
            </CardContent>
          </Card>
        )}
      </section>

      <section className="mt-6 grid gap-4 lg:grid-cols-2" aria-labelledby="axes">
        <Card>
          <CardHeader><CardTitle id="axes">{tr("Axes analytiques", "Analytic axes")}</CardTitle></CardHeader>
          <CardContent>
            <p className="text-muted-foreground mb-3 text-sm">{tr("Catalogue d'identité (site, projet…). Les ventilations restent sur les centres : un axe ne cumule pas les montants.", "Identity catalogue (site, project…). Allocations stay on cost centres: an axis does not accumulate amounts.")}</p>
            {axes.items.length === 0 ? (
              <p role="status" className="text-muted-foreground">{tr("Aucun axe. Créez par exemple SITE ou PROJET.", "No axis yet. Create SITE or PROJECT, for example.")}</p>
            ) : (
              <ul className="divide-y">
                {axes.items.map(axis => (
                  <li key={axis.id} className="flex flex-wrap items-center gap-3 py-2">
                    <span className="font-mono text-sm">{axis.code}</span>
                    <span>{axis.label}</span>
                    {!axis.is_active && <span className="text-muted-foreground text-xs">{tr("inactif", "inactive")}</span>}
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
        {writable && (
          <Card>
            <CardHeader><CardTitle>{tr("Créer un axe", "Create an analytic axis")}</CardTitle></CardHeader>
            <CardContent>
              <ActionForm action={createAxisAction.bind(null, companyId, english)} submitLabel={tr("Créer l'axe", "Create axis")} pendingLabel={tr("Enregistrement…", "Saving…")} resetOnSuccess>
                <div className="grid gap-4 sm:grid-cols-2">
                  <Field name="code" label={tr("Code", "Code")} required maxLength={64} placeholder="SITE" />
                  <Field name="label" label={tr("Libellé", "Name")} required maxLength={200} />
                </div>
              </ActionForm>
            </CardContent>
          </Card>
        )}
      </section>

      <section className="mt-6" aria-labelledby="lignes">
        <h2 id="lignes" className="mb-3 text-lg font-semibold">{tr("Lignes de charges et de produits", "Expense and income lines")}</h2>
        <nav className="mb-3 flex flex-wrap gap-2 text-sm" aria-label={tr("Filtrer les lignes", "Filter lines")}>
          <Link href={href({ filtre: undefined, debut: undefined })} aria-current={pendingOnly ? undefined : "page"} className="rounded-full border px-3 py-1 aria-[current=page]:bg-primary aria-[current=page]:text-primary-foreground">{tr("Toutes", "All")}</Link>
          <Link href={href({ filtre: "a-ventiler", debut: undefined })} aria-current={pendingOnly ? "page" : undefined} className="rounded-full border px-3 py-1 aria-[current=page]:bg-primary aria-[current=page]:text-primary-foreground">{tr("À ventiler", "To allocate")}</Link>
        </nav>
        {lines.items.length === 0 ? (
          <p role="status" className="text-muted-foreground">{tr("Aucune ligne validée de charges ou de produits pour ce filtre.", "No posted expense or income line for this filter.")}</p>
        ) : (
          <ul className="space-y-3">
            {lines.items.map(line => (
              <li key={line.line_id} data-line={line.line_id} className="rounded-xl border p-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className="font-medium">{line.account_number} — {line.account_label}</p>
                    <p className="text-muted-foreground text-sm">
                      {formatDate(line.entry_date, locale)} · {line.journal_code}{line.entry_number === null ? "" : ` n° ${line.entry_number}`} · {line.line_label ?? line.entry_label}
                    </p>
                  </div>
                  <div className="text-right">
                    <p className="font-semibold tabular-nums">{money(line.amount)}</p>
                    <p className={line.allocated ? "text-sm text-emerald-700 dark:text-emerald-400" : "text-sm text-amber-700 dark:text-amber-300"}>{line.allocated ? tr("Ventilée", "Allocated") : tr("À ventiler", "To allocate")}{line.version > 0 ? tr(` · correction ${line.version}`, ` · correction ${line.version}`) : ""}</p>
                  </div>
                </div>
                {writable && !line.allocated && centers.items.length > 0 && (
                  <details className="mt-3">
                    <summary className="text-primary cursor-pointer text-sm font-medium">{tr("Ventiler cette ligne", "Allocate this line")}</summary>
                    <div className="mt-3">
                      <ActionForm action={allocateLineAction.bind(null, companyId, line.line_id, english)} submitLabel={tr("Ventiler", "Allocate")} pendingLabel={tr("Enregistrement…", "Saving…")}>
                        <p className="text-muted-foreground text-sm">{tr("Poids entiers par centre (ex. 60 et 40, ou 1 pour tout affecter à un centre). Le montant est réparti exactement ; une erreur se corrige ensuite par une correction motivée.", "Whole-number weights per cost centre (e.g. 60 and 40, or 1 to assign everything to one centre). The amount is split exactly; mistakes are fixed later with a correction and a reason.")}</p>
                        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                          {centers.items.map(center => (
                            <Field key={center.id} id={`ventiler-${line.line_id}-${center.id}`} name={`poids_${center.id}`} label={`${center.code} — ${center.label}`} type="number" min={0} max={1000000} step={1} inputMode="numeric" />
                          ))}
                        </div>
                      </ActionForm>
                    </div>
                  </details>
                )}
                {writable && line.allocated && centers.items.length > 0 && (
                  <details className="mt-3">
                    <summary className="text-primary cursor-pointer text-sm font-medium">{tr("Corriger la ventilation", "Correct the allocation")}</summary>
                    <div className="mt-3">
                      <ActionForm action={correctAllocationAction.bind(null, companyId, line.line_id, line.version, english)} submitLabel={tr("Enregistrer la correction", "Save correction")} pendingLabel={tr("Enregistrement…", "Saving…")}>
                        <p className="text-muted-foreground text-sm">{tr("Nouvelle répartition complète. La ventilation initiale est conservée et la correction est tracée dans l'audit ; le grand livre n'est pas modifié.", "New full split. The original allocation is kept and the correction is recorded in the audit log; the ledger is not changed.")}</p>
                        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                          {centers.items.map(center => (
                            <Field key={center.id} id={`corriger-${line.line_id}-${center.id}`} name={`poids_${center.id}`} label={`${center.code} — ${center.label}`} type="number" min={0} max={1000000} step={1} inputMode="numeric" />
                          ))}
                        </div>
                        <Field id={`motif-${line.line_id}`} name="reason" label={tr("Motif (conservé dans l'audit)", "Reason (kept in the audit log)")} required minLength={3} maxLength={500} />
                      </ActionForm>
                    </div>
                  </details>
                )}
              </li>
            ))}
          </ul>
        )}
        <nav className="mt-3 flex gap-3 text-sm" aria-label={tr("Pagination", "Pagination")}>
          {offset > 0 && <Link href={href({ debut: String(Math.max(0, offset - PAGE)) })} className="text-primary underline-offset-4 hover:underline">{tr("Précédent", "Previous")}</Link>}
          {offset + lines.items.length < lines.total && <Link href={href({ debut: String(offset + PAGE) })} className="text-primary underline-offset-4 hover:underline">{tr("Suivant", "Next")}</Link>}
        </nav>
      </section>
    </>
  );
}
