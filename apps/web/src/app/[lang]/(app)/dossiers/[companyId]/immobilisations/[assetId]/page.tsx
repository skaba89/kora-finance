import Link from "next/link";
import { notFound } from "next/navigation";

import { DisposalForm } from "@/components/assets/disposal-form";
import { DataTable } from "@/components/data-table";
import { Download } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { PageHeader } from "@/components/page-header";
import { disposalProposalAction } from "@/lib/actions/assets";
import { api, read } from "@/lib/api/server";
import { can, getCompany, getModuleCapabilities } from "@/lib/dal";
import { depreciationExportHref } from "@/lib/exports";
import { currencyDecimals, formatDate, formatMoney } from "@/lib/format";
import { getDictionary } from "@/lib/i18n/server";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

export default async function FixedAssetPage({ params }: PageProps<"/[lang]/dossiers/[companyId]/immobilisations/[assetId]">) {
  const { companyId, assetId } = await params;
  if (!UUID.test(assetId)) notFound();
  const [company, { locale }, capabilities] = await Promise.all([getCompany(companyId), getDictionary(), getModuleCapabilities(companyId)]);
  const enabled = capabilities.some(c => c.module === "assets" && c.configured_status === "enabled");
  if (!can(company, "entries:read") || !enabled) notFound();
  const tr = (fr: string, en: string) => (locale === "en" ? en : fr);
  const { asset, periods } = await read((await api()).GET("/api/v1/companies/{company_id}/fixed-assets/{asset_id}/schedule", {
    params: { path: { company_id: companyId, asset_id: assetId } },
  }));
  const writable = can(company, "entries:write");
  const money = (amount: string) => formatMoney(BigInt(amount), asset.currency, locale);
  const base = (BigInt(asset.cost) - BigInt(asset.residual)).toString();
  const today = new Date().toISOString().slice(0, 10);
  return (
    <>
      <p className="mb-2 text-sm"><Link href={`/dossiers/${companyId}/immobilisations`} className="text-primary underline-offset-4 hover:underline">← {tr("Registre", "Register")}</Link></p>
      <PageHeader title={`${asset.code} — ${asset.label}`} subtitle={tr("Échéancier d'amortissement linéaire", "Straight-line depreciation schedule")} />
      <dl className="mb-4 grid gap-3 sm:grid-cols-4">
        {([
          [tr("Acquisition", "Acquired"), formatDate(asset.acquired_on, locale)],
          [tr("Coût", "Cost"), money(asset.cost)],
          [tr("Valeur résiduelle", "Residual value"), money(asset.residual)],
          [tr("Périodes", "Periods"), String(asset.periods)],
        ] as const).map(([label, value]) => (
          <div key={label} className="rounded-xl border p-3">
            <dt className="text-muted-foreground text-sm">{label}</dt>
            <dd className="wrap-anywhere font-semibold tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>
      <section className="mb-4 rounded-xl border p-4" aria-label={tr("Synthèse prévisionnelle", "Projected summary")}>
        <h2 className="mb-2 font-semibold">{tr("Synthèse prévisionnelle", "Projected summary")}</h2>
        <dl className="grid gap-3 sm:grid-cols-3">
          {([
            [tr("Base amortissable", "Depreciable base"), money(base)],
            [tr("Cumul prévu à terme", "Projected total depreciation"), money(periods.at(-1)?.accumulated ?? "0")],
            [tr("Valeur nette à terme", "Final carrying amount"), money(periods.at(-1)?.carrying_amount ?? asset.cost)],
          ] as const).map(([label, value]) => (
            <div key={label}>
              <dt className="text-muted-foreground text-sm">{label}</dt>
              <dd className="wrap-anywhere font-semibold tabular-nums">{value}</dd>
            </div>
          ))}
        </dl>
        <p className="text-muted-foreground mt-2 text-xs">{tr("Projection de l'échéancier, non comptabilisée.", "Schedule projection, not posted to the ledger.")}</p>
      </section>
      <div className="mb-4 flex flex-wrap items-center gap-2 text-sm">
        <span className="text-muted-foreground">{tr("Exporter l'échéancier", "Export the schedule")}</span>
        <div className="flex flex-wrap items-center gap-2" role="group" aria-label={tr("Exporter l'échéancier", "Export the schedule")}>
          {(["pdf", "xlsx"] as const).map(format => (
            <Button key={format} asChild variant="outline" size="sm">
              <a href={depreciationExportHref(companyId, format, asset.id)} download>
                <Download aria-hidden className="size-4" />
                {format === "pdf" ? "PDF" : "Excel"}
              </a>
            </Button>
          ))}
        </div>
      </div>
      <ul className="space-y-2 sm:hidden">
        {periods.map(p => (
          <li key={p.period} className="rounded-xl border p-3 text-sm">
            <p className="font-medium">{tr("Période", "Period")} {p.period}</p>
            <p className="tabular-nums">{tr("Dotation", "Charge")} : {money(p.expense)}</p>
            <p className="tabular-nums">{tr("Valeur nette", "Carrying amount")} : {money(p.carrying_amount)}</p>
          </li>
        ))}
      </ul>
      <DataTable label={tr("Échéancier d'amortissement", "Depreciation schedule")} desktopOnly>
        <thead>
          <tr>
            <th scope="col">{tr("Période", "Period")}</th>
            <th scope="col" className="text-right">{tr("Dotation", "Charge")}</th>
            <th scope="col" className="text-right">{tr("Cumul", "Accumulated")}</th>
            <th scope="col" className="text-right">{tr("Valeur nette", "Carrying amount")}</th>
          </tr>
        </thead>
        <tbody>
          {periods.map(p => (
            <tr key={p.period}>
              <td>{p.period}</td>
              <td className="text-right tabular-nums">{money(p.expense)}</td>
              <td className="text-right tabular-nums">{money(p.accumulated)}</td>
              <td className="text-right tabular-nums">{money(p.carrying_amount)}</td>
            </tr>
          ))}
        </tbody>
      </DataTable>
      <p className="text-muted-foreground mt-4 text-xs">
        {tr("Calcul en périodes complètes, sans prorata temporis ni écriture comptable : à valider par un expert-comptable guinéen.", "Full periods, no pro rata temporis and no accounting entry: to be validated by a Guinean chartered accountant.")}
      </p>

      {writable ? (
        <Card className="mt-6">
          <CardContent className="pt-6">
            <DisposalForm
              action={disposalProposalAction.bind(
                null,
                companyId,
                assetId,
                currencyDecimals(asset.currency),
                locale === "en",
                asset.periods,
              )}
              currency={asset.currency}
              locale={locale}
              maxPeriods={asset.periods}
              defaultDate={today}
              labels={{
                title: tr("Proposer une cession", "Propose a disposal"),
                date: tr("Date de cession", "Disposal date"),
                proceeds: tr(`Produit de cession (${asset.currency})`, `Disposal proceeds (${asset.currency})`),
                periods: tr("Périodes d'amortissement écoulées", "Completed depreciation periods"),
                periodsHint: tr(
                  "Périodes complètes uniquement, sans prorata : à valider par un expert-comptable guinéen.",
                  "Full periods only, no pro rata: to be validated by a Guinean chartered accountant.",
                ),
                kind: tr("Nature proposée", "Proposed kind"),
                kindCurrent: tr("Cession courante (654 / 754)", "Current disposal (654 / 754)"),
                kindHao: tr("Hors activités ordinaires (81 / 82)", "Non-ordinary activities (81 / 82)"),
                note: tr("Commentaire (facultatif)", "Note (optional)"),
                preview: tr("Aperçu des écritures", "Preview entries"),
                record: tr("Enregistrer la proposition", "Record proposal"),
                pending: tr("Enregistrement…", "Saving…"),
                previewTitle: tr("Proposition (non comptabilisée)", "Proposal (not posted)"),
                role: tr("Rôle", "Role"),
                accounts: tr("Comptes suggérés", "Suggested accounts"),
                debit: tr("Débit", "Debit"),
                credit: tr("Crédit", "Credit"),
                carrying: tr("Valeur nette", "Carrying amount"),
                result: tr("Écart (produit - VNA)", "Difference (proceeds - NBV)"),
                accumulated: tr("Amortissements cumulés", "Accumulated depreciation"),
                neverPosted: tr(
                  "Aucune écriture n'est créée ni validée. Comptes indicatifs SYSCOHADA.",
                  "No journal entry is created or posted. Indicative SYSCOHADA accounts.",
                ),
              }}
            />
          </CardContent>
        </Card>
      ) : null}
    </>
  );
}
