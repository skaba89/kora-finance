import Link from "next/link";
import { notFound } from "next/navigation";
import { Landmark, Layers, Package } from "lucide-react";

import { ActionForm } from "@/components/forms/action-form";
import { Field } from "@/components/forms/field";
import { KpiCard } from "@/components/kpi-card";
import { PageHeader } from "@/components/page-header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { DataTable } from "@/components/data-table";
import { createAssetAction } from "@/lib/actions/assets";
import { api, read } from "@/lib/api/server";
import { can, getCompany, getModuleCapabilities } from "@/lib/dal";
import { currencyDecimals, formatDate, formatMoney } from "@/lib/format";
import { getDictionary } from "@/lib/i18n/server";

const PAGE = 50;

export default async function FixedAssetsPage({ params, searchParams }: PageProps<"/[lang]/dossiers/[companyId]/immobilisations">) {
  const { companyId } = await params;
  const query = await searchParams;
  const [company, { locale }, capabilities] = await Promise.all([getCompany(companyId), getDictionary(), getModuleCapabilities(companyId)]);
  const enabled = capabilities.some(c => c.module === "assets" && c.configured_status === "enabled");
  if (!can(company, "entries:read") || !enabled) notFound();
  const tr = (fr: string, en: string) => (locale === "en" ? en : fr);
  const offset = Math.max(0, Number.parseInt(typeof query.debut === "string" ? query.debut : "0", 10) || 0);
  const client = await api();
  const [page, summary] = await Promise.all([
    read(client.GET("/api/v1/companies/{company_id}/fixed-assets", { params: { path: { company_id: companyId }, query: { limit: PAGE, offset } } })),
    read(client.GET("/api/v1/companies/{company_id}/fixed-assets/summary", { params: { path: { company_id: companyId } } })),
  ]);
  const currency = company.company.currency;
  const money = (amount: string, code = currency) => formatMoney(BigInt(amount), code, locale);
  const own = summary.find(row => row.currency === currency);
  const writable = can(company, "entries:write");
  const base = `/dossiers/${companyId}/immobilisations`;
  return (
    <>
      <PageHeader
        title={tr("Immobilisations", "Fixed assets")}
        subtitle={tr("Registre et échéanciers d'amortissement linéaire, sans écriture comptable automatique", "Register and straight-line depreciation schedules, with no automatic accounting entry")}
      />
      <section className="grid gap-3 sm:grid-cols-3" aria-label={tr("Synthèse du registre", "Register summary")}>
        <KpiCard label={tr("Immobilisations", "Assets")} value={String(own?.count ?? 0)} icon={Package} />
        <KpiCard label={tr("Valeur d'origine", "Original cost")} value={money(own?.cost ?? "0")} icon={Landmark} primary />
        <KpiCard label={tr("Base amortissable", "Depreciable base")} value={money(own?.depreciable_base ?? "0")} hint={tr("Coût moins valeur résiduelle", "Cost less residual value")} icon={Layers} />
      </section>

      {writable && (
        <Card className="mt-4">
          <CardHeader><CardTitle>{tr("Inscrire une immobilisation", "Record a fixed asset")}</CardTitle></CardHeader>
          <CardContent>
            <ActionForm
              action={createAssetAction.bind(null, companyId, currencyDecimals(currency), locale === "en")}
              submitLabel={tr("Enregistrer", "Save")}
              pendingLabel={tr("Enregistrement…", "Saving…")}
              resetOnSuccess
            >
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                <Field name="code" label={tr("Référence", "Reference")} required maxLength={64} placeholder="IMM-2026-001" />
                <Field name="label" label={tr("Désignation", "Description")} required maxLength={200} />
                <Field name="acquired_on" label={tr("Date d'acquisition", "Acquisition date")} type="date" required />
                <Field name="cost" label={`${tr("Coût d'acquisition", "Acquisition cost")} (${currency})`} inputMode="numeric" required />
                <Field name="residual" label={`${tr("Valeur résiduelle", "Residual value")} (${currency})`} inputMode="numeric" defaultValue="0" />
                <Field
                  name="periods"
                  label={tr("Durée (nombre de périodes)", "Duration (number of periods)")}
                  type="number"
                  min={1}
                  max={1200}
                  required
                  hint={tr("Une période par exercice. Sans prorata temporis : méthode à valider par un expert-comptable guinéen.", "One period per fiscal year. No pro rata temporis: method to be validated by a Guinean chartered accountant.")}
                />
              </div>
            </ActionForm>
          </CardContent>
        </Card>
      )}

      <section className="mt-6" aria-labelledby="registre">
        <h2 id="registre" className="mb-3 text-lg font-semibold">{tr("Registre", "Register")}</h2>
        {page.items.length === 0 ? (
          <p role="status" className="text-muted-foreground">{tr("Aucune immobilisation inscrite.", "No fixed assets recorded.")}</p>
        ) : (
          <>
            <ul className="space-y-3 sm:hidden">
              {page.items.map(asset => (
                <li key={asset.id}>
                  <Link href={`${base}/${asset.id}`} className="block rounded-xl border p-4 hover:bg-muted/50">
                    <p className="font-medium">{asset.code} — {asset.label}</p>
                    <p className="text-muted-foreground text-sm">{formatDate(asset.acquired_on, locale)} · {asset.periods} {tr("périodes", "periods")}</p>
                    <p className="mt-1 font-semibold tabular-nums">{money(asset.cost, asset.currency)}</p>
                  </Link>
                </li>
              ))}
            </ul>
            <DataTable label={tr("Registre des immobilisations", "Fixed asset register")} desktopOnly>
              <thead>
                <tr>
                  <th scope="col">{tr("Référence", "Reference")}</th>
                  <th scope="col">{tr("Désignation", "Description")}</th>
                  <th scope="col">{tr("Acquisition", "Acquired")}</th>
                  <th scope="col" className="text-right">{tr("Coût", "Cost")}</th>
                  <th scope="col" className="text-right">{tr("Résiduelle", "Residual")}</th>
                  <th scope="col" className="text-right">{tr("Périodes", "Periods")}</th>
                </tr>
              </thead>
              <tbody>
                {page.items.map(asset => (
                  <tr key={asset.id}>
                    <td><Link href={`${base}/${asset.id}`} className="text-primary font-medium underline-offset-4 hover:underline">{asset.code}</Link></td>
                    <td>{asset.label}</td>
                    <td>{formatDate(asset.acquired_on, locale)}</td>
                    <td className="text-right tabular-nums">{money(asset.cost, asset.currency)}</td>
                    <td className="text-right tabular-nums">{money(asset.residual, asset.currency)}</td>
                    <td className="text-right tabular-nums">{asset.periods}</td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
            <nav className="mt-3 flex gap-3 text-sm" aria-label={tr("Pagination", "Pagination")}>
              {offset > 0 && <Link href={`${base}?debut=${Math.max(0, offset - PAGE)}`} className="text-primary underline-offset-4 hover:underline">{tr("Précédent", "Previous")}</Link>}
              {page.items.length === PAGE && <Link href={`${base}?debut=${offset + PAGE}`} className="text-primary underline-offset-4 hover:underline">{tr("Suivant", "Next")}</Link>}
            </nav>
          </>
        )}
      </section>
    </>
  );
}
