import Link from "next/link";
import { notFound } from "next/navigation";

import { DataTable } from "@/components/data-table";
import { ActionForm } from "@/components/forms/action-form";
import { PageHeader } from "@/components/page-header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { createFundingLinkAction, createFundingPackAction, revokeFundingLinkAction } from "@/lib/actions/funding";
import { api, read } from "@/lib/api/server";
import { can, getCompany, getFiscalYears, getModuleCapabilities } from "@/lib/dal";
import { formatDate, formatDateTime } from "@/lib/format";
import { FUNDING_KIND_LABELS, formatBytes, linkStatus } from "@/lib/funding";
import { getDictionary } from "@/lib/i18n/server";
import { pickFiscalYear } from "@/lib/periods";

import { CreateLinkForm } from "./create-link-form";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

export default async function FundingPage({ params, searchParams }: PageProps<"/[lang]/dossiers/[companyId]/financement">) {
  const { companyId } = await params;
  const query = await searchParams;
  const [company, { locale }, capabilities] = await Promise.all([getCompany(companyId), getDictionary(), getModuleCapabilities(companyId)]);
  const enabled = capabilities.some(c => c.module === "funding" && c.configured_status === "enabled");
  if (!can(company, "funding:share") || !enabled) notFound();
  const english = locale === "en";
  const tr = (fr: string, en: string) => (english ? en : fr);
  const base = `/dossiers/${companyId}/financement`;
  const client = await api();
  const path = { company_id: companyId };
  const selectedLink = typeof query.lien === "string" && UUID.test(query.lien) ? query.lien : null;
  const [years, packs, links, accesses] = await Promise.all([
    getFiscalYears(companyId),
    read(client.GET("/api/v1/companies/{company_id}/funding/packs", { params: { path, query: { limit: 20 } } })),
    read(client.GET("/api/v1/companies/{company_id}/funding/links", { params: { path, query: { limit: 50 } } })),
    selectedLink
      ? read(client.GET("/api/v1/companies/{company_id}/funding/links/{link_id}/accesses", { params: { path: { company_id: companyId, link_id: selectedLink }, query: { limit: 50 } } }))
      : Promise.resolve(null),
  ]);
  const year = pickFiscalYear(years, undefined, new Date().toISOString().slice(0, 10));
  const writable = !company.company.archived_at;
  const now = new Date();
  const statusLabel = {
    active: [tr("Actif", "Active"), "border-emerald-300 bg-emerald-50 text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950 dark:text-emerald-200"],
    expired: [tr("Expiré", "Expired"), "border-slate-300 bg-slate-50 text-slate-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300"],
    revoked: [tr("Révoqué", "Revoked"), "border-red-300 bg-red-50 text-red-800 dark:border-red-800 dark:bg-red-950 dark:text-red-200"],
  } as const;
  const recipientOf = new Map(links.items.map(link => [link.id, link.recipient]));
  const kindLabel = (kind: keyof typeof FUNDING_KIND_LABELS) => FUNDING_KIND_LABELS[kind][english ? 1 : 0];

  return (
    <>
      <PageHeader
        title={tr("Dossier de financement", "Funding pack")}
        subtitle={tr(
          "Documents figés à transmettre à une banque ou une IMF, par un lien de consultation limité dans le temps et révocable.",
          "Frozen documents to send to a bank or MFI, through a time-limited, revocable viewing link.",
        )}
      />
      {writable && year && (
        <Card className="mb-4">
          <CardHeader><CardTitle>{tr("Générer un dossier", "Generate a pack")}</CardTitle></CardHeader>
          <CardContent>
            <p className="text-muted-foreground mb-3 text-sm">{tr(
              "Synthèse, états financiers, tableau des flux de trésorerie et balance sont calculés sur les écritures validées, puis figés : ils ne changent plus, même si la comptabilité évolue. La génération compte dans le quota d'exports.",
              "Summary, financial statements, cash flow statement and trial balance are computed from posted entries, then frozen: they no longer change, even if the accounts do. Generation counts towards the export quota.",
            )}</p>
            <ActionForm action={createFundingPackAction.bind(null, companyId, english)} submitLabel={tr("Générer et figer", "Generate and freeze")} pendingLabel={tr("Génération…", "Generating…")}>
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="grid gap-1 text-sm">
                  {tr("Exercice", "Fiscal year")}
                  <select name="fiscal_year_id" required defaultValue={year.id} className="bg-background min-h-11 rounded-lg border px-3 text-base">
                    {years.map(item => <option key={item.id} value={item.id}>{item.start_date} — {item.end_date}</option>)}
                  </select>
                </label>
                <label className="grid gap-1 text-sm">
                  {tr("Arrêté au (facultatif, fin d'exercice par défaut)", "As of (optional, defaults to year end)")}
                  <input name="date_to" type="date" className="bg-background min-h-11 rounded-lg border px-3" />
                </label>
              </div>
            </ActionForm>
          </CardContent>
        </Card>
      )}
      {!year && <p role="status" className="mb-4">{tr("Aucun exercice disponible.", "No fiscal year available.")}</p>}

      <section aria-labelledby="paquets" className="space-y-3">
        <h2 id="paquets" className="text-lg font-semibold">{tr("Dossiers générés", "Generated packs")}</h2>
        {packs.items.length === 0 && <p role="status">{tr("Aucun dossier généré pour l'instant.", "No pack generated yet.")}</p>}
        {packs.items.map(pack => (
          <Card key={pack.id} data-funding-pack={pack.id}>
            <CardHeader>
              <CardTitle className="text-base">
                {tr("Période du", "Period from")} {formatDate(pack.date_from, locale)} {tr("au", "to")} {formatDate(pack.date_to, locale)}
                <span className="text-muted-foreground ml-2 text-xs font-normal">{tr("généré le", "generated on")} {formatDateTime(pack.created_at, locale)}</span>
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <ul className="grid gap-2 sm:grid-cols-2" aria-label={tr("Documents", "Documents")}>
                {pack.documents.map(document => (
                  <li key={document.kind}>
                    <a href={`${base}/documents/${pack.id}/${document.kind}`} className="text-primary flex min-h-11 items-center justify-between gap-2 rounded-lg border px-3 text-sm underline-offset-4 hover:underline">
                      <span>{kindLabel(document.kind)}</span>
                      <span className="text-muted-foreground text-xs">{formatBytes(document.size_bytes, english ? "en" : "fr")}</span>
                    </a>
                  </li>
                ))}
              </ul>
              {writable && (
                <details>
                  <summary className="text-primary cursor-pointer text-sm font-medium">{tr("Partager ce dossier", "Share this pack")}</summary>
                  <div className="mt-3">
                    <CreateLinkForm action={createFundingLinkAction.bind(null, companyId, pack.id, english)} english={english} />
                  </div>
                </details>
              )}
            </CardContent>
          </Card>
        ))}
        {packs.total > packs.items.length && (
          <p className="text-muted-foreground text-sm">{tr(`${packs.items.length} dossiers les plus récents affichés sur ${packs.total}.`, `${packs.items.length} most recent of ${packs.total} packs shown.`)}</p>
        )}
      </section>

      <section aria-labelledby="liens" className="mt-6 space-y-3">
        <h2 id="liens" className="text-lg font-semibold">{tr("Liens de consultation", "Viewing links")}</h2>
        {links.items.length === 0 ? (
          <p role="status">{tr("Aucun lien créé.", "No link created.")}</p>
        ) : (
          <DataTable label={tr("Liens de consultation du dossier de financement", "Funding pack viewing links")}>
            <thead>
              <tr>
                <th scope="col">{tr("Destinataire", "Recipient")}</th>
                <th scope="col">{tr("État", "Status")}</th>
                <th scope="col">{tr("Expire le", "Expires on")}</th>
                <th scope="col" className="text-right">{tr("Consultations", "Views")}</th>
                <th scope="col">{tr("Dernière consultation", "Last viewed")}</th>
                <th scope="col"><span className="sr-only">{tr("Actions", "Actions")}</span></th>
              </tr>
            </thead>
            <tbody>
              {links.items.map(link => {
                const status = linkStatus(link, now);
                return (
                  <tr key={link.id} data-funding-link-row={link.recipient}>
                    <th scope="row" className="wrap-anywhere">{link.recipient}</th>
                    <td><span className={`rounded-full border px-2 py-0.5 text-xs font-medium ${statusLabel[status][1]}`}>{statusLabel[status][0]}</span></td>
                    <td>{formatDateTime(link.expires_at, locale)}</td>
                    <td className="text-right tabular-nums">{link.access_count}</td>
                    <td>{link.last_access_at ? formatDateTime(link.last_access_at, locale) : "—"}</td>
                    <td>
                      <div className="flex flex-wrap items-center gap-2">
                        <Link href={`${base}?lien=${link.id}#consultations`} className="text-primary text-sm underline-offset-4 hover:underline">{tr("Consultations", "Views")}</Link>
                        {writable && status === "active" && (
                          <ActionForm
                            action={revokeFundingLinkAction.bind(null, companyId, link.id, english)}
                            submitLabel={tr("Révoquer", "Revoke")}
                            pendingLabel={tr("Révocation…", "Revoking…")}
                            variant="destructive"
                            confirm={tr(`Révoquer définitivement le lien de « ${link.recipient} » ?`, `Permanently revoke the link for "${link.recipient}"?`)}
                          />
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </DataTable>
        )}
      </section>

      {selectedLink && accesses && (
        <section id="consultations" aria-labelledby="consultations-titre" className="mt-6 space-y-3">
          <h2 id="consultations-titre" className="text-lg font-semibold">
            {tr("Consultations du lien", "Link views")} — {recipientOf.get(selectedLink) ?? "—"}
          </h2>
          {accesses.items.length === 0 ? (
            <p role="status">{tr("Ce lien n'a pas encore été consulté.", "This link has not been viewed yet.")}</p>
          ) : (
            <DataTable label={tr("Consultations du lien", "Link views")}>
              <thead>
                <tr>
                  <th scope="col">{tr("Date", "Date")}</th>
                  <th scope="col">{tr("Action", "Action")}</th>
                  <th scope="col">{tr("Adresse IP", "IP address")}</th>
                  <th scope="col">{tr("Navigateur", "Browser")}</th>
                </tr>
              </thead>
              <tbody>
                {accesses.items.map(access => (
                  <tr key={access.id}>
                    <td>{formatDateTime(access.accessed_at, locale)}</td>
                    <td>{access.document_kind ? `${tr("Téléchargement", "Download")} : ${kindLabel(access.document_kind)}` : tr("Ouverture du dossier", "Pack opened")}</td>
                    <td className="tabular-nums">{access.ip_address ?? "—"}</td>
                    <td className="text-muted-foreground max-w-64 truncate text-xs" title={access.user_agent ?? undefined}>{access.user_agent ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
          )}
          <Link href={base} className="text-primary text-sm underline-offset-4 hover:underline">{tr("Fermer", "Close")}</Link>
        </section>
      )}

      <p className="text-muted-foreground mt-6 text-xs">{tr(
        "Le contenu de la synthèse de financement et la présentation des documents sont à valider par un expert-comptable guinéen. Seule l'empreinte des liens est conservée : un lien perdu ne peut pas être réaffiché, il faut en créer un nouveau.",
        "The content of the funding summary and the presentation of the documents are to be validated by a Guinean chartered accountant. Only a fingerprint of each link is kept: a lost link cannot be shown again; create a new one.",
      )}</p>
    </>
  );
}
