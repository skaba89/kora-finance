import Link from "next/link";
import { Banknote, Building2, Download, Landmark, Users } from "lucide-react";

import { DataTable } from "@/components/data-table";
import { ActionForm } from "@/components/forms/action-form";
import { Field } from "@/components/forms/field";
import { InlineAction } from "@/components/forms/inline-action";
import { KpiCard } from "@/components/kpi-card";
import { PageHeader } from "@/components/page-header";
import { PayrollChecks } from "@/components/payroll/checks";
import { SimulationBanner } from "@/components/payroll/simulation-banner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { cancelRunAction, finalizeRunAction, recalculateRunAction } from "@/lib/actions/payroll";
import { api, read } from "@/lib/api/server";
import { payrollJournalExportHref } from "@/lib/exports";
import { formatDateTime } from "@/lib/format";
import { PROPOSAL_LINES, RUN_STATUSES, label, monthLabel } from "@/lib/payroll";
import { pageOffset, payrollPage } from "@/lib/payroll-access";

const PAGE = 50;

export default async function PayrollRunPage({ params, searchParams }: PageProps<"/[lang]/dossiers/[companyId]/paie/lots/[runId]">) {
  const { companyId, runId } = await params;
  const { tr, english, locale, money, writable, base, t } = await payrollPage(companyId, runId);
  const offset = pageOffset((await searchParams).debut);
  const client = await api();
  const path = { company_id: companyId, run_id: runId };
  const [run, slips, proposal] = await Promise.all([
    read(client.GET("/api/v1/companies/{company_id}/payroll/runs/{run_id}", { params: { path } })),
    read(client.GET("/api/v1/companies/{company_id}/payroll/runs/{run_id}/payslips", { params: { path, query: { limit: PAGE, offset } } })),
    read(client.GET("/api/v1/companies/{company_id}/payroll/runs/{run_id}/entry-proposal", { params: { path } })),
  ]);
  const month = monthLabel(run.period, locale);
  const { totals } = run;
  const self = `${base}/lots/${runId}`;
  return (
    <>
      <p className="mb-2 text-sm"><Link href={base} className="text-primary underline-offset-4 hover:underline">← {tr("Paie", "Payroll")}</Link></p>
      <PageHeader
        title={tr(`Paie simulée — ${month}`, `Simulated payroll — ${month}`)}
        actions={<Badge variant={run.status === "FINALIZED" ? "default" : "secondary"} data-run-status={run.status}>{label(RUN_STATUSES, run.status, locale)}</Badge>}
      />
      <SimulationBanner english={english} />
      {run.cancelled_at && (
        <p className="mb-4 rounded-xl border p-3 text-sm">{tr("Annulé le", "Cancelled on")} {formatDateTime(run.cancelled_at, locale)} — {tr("motif :", "reason:")} {run.cancel_reason}</p>
      )}
      {run.status === "FINALIZED" && run.finalized_at && (
        <p className="mb-4 rounded-xl border p-3 text-sm">{tr("Arrêté le", "Finalised on")} {formatDateTime(run.finalized_at, locale)} — {tr("bulletins et éléments ne sont plus modifiables.", "payslips and items can no longer be changed.")}</p>
      )}
      {run.outdated && (
        <p role="status" className="border-destructive mb-4 rounded-xl border p-3 text-sm">{tr("Le registre a changé depuis le calcul : recalculez le lot avant de l'arrêter.", "The register has changed since the calculation: recalculate the run before finalising it.")}</p>
      )}

      <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4" aria-label={tr("Totaux du lot", "Run totals")}>
        <KpiCard label={tr("Bulletins", "Payslips")} value={String(totals.slips)} icon={Users} />
        <KpiCard label={tr("Brut", "Gross")} value={money(totals.gross)} icon={Landmark} />
        <KpiCard label={tr("Net à payer", "Net payable")} value={money(totals.net_payable)} icon={Banknote} primary />
        <KpiCard label={tr("Coût employeur", "Employer cost")} value={money(totals.employer_cost)} hint={tr("Brut + CNSS patronale + VF", "Gross + employer CNSS + VF")} icon={Building2} />
      </section>

      <div className="my-4 flex flex-wrap items-start gap-3">
        {(["pdf", "xlsx"] as const).map(format => (
          <Button key={format} asChild variant="outline" size="sm">
            <a href={payrollJournalExportHref(companyId, format, runId)} download>
              <Download aria-hidden className="size-4" />
              {tr("Journal de paie", "Payroll journal")} {format === "pdf" ? "PDF" : "Excel"}
            </a>
          </Button>
        ))}
        {writable && run.status === "DRAFT" && (
          <>
            <InlineAction action={recalculateRunAction.bind(null, companyId, runId, english)} label={tr("Recalculer", "Recalculate")} pendingLabel={t.common.pending} showSuccess />
            <InlineAction
              action={finalizeRunAction.bind(null, companyId, runId, run.revision, english)}
              label={tr("Arrêter le lot", "Finalise run")}
              pendingLabel={t.common.pending}
              variant="secondary"
              confirm={tr("Arrêter ce lot ? Il ne sera plus modifiable : seule une annulation motivée restera possible.", "Finalise this run? It can no longer be changed: only a cancellation with a reason will remain possible.")}
              showSuccess
            />
          </>
        )}
      </div>

      <section aria-labelledby="bulletins">
        <h2 id="bulletins" className="mb-3 text-lg font-semibold">{tr("Bulletins simulés", "Simulated payslips")}</h2>
        <ul className="space-y-3 sm:hidden">
          {slips.items.map(slip => (
            <li key={slip.id}>
              <Link href={`${base}/bulletins/${slip.id}`} className="hover:bg-muted/50 block rounded-xl border p-4">
                <p className="font-medium wrap-anywhere">{slip.matricule} — {slip.full_name}</p>
                <p className="text-sm tabular-nums">{tr("Brut", "Gross")} : {money(slip.gross)}</p>
                <p className="font-semibold tabular-nums">{tr("Net à payer", "Net payable")} : {money(slip.net_payable)}</p>
                {slip.warnings.length > 0 && <p className="text-muted-foreground text-sm">{slip.warnings.length} {tr("avertissement(s)", "warning(s)")}</p>}
              </Link>
            </li>
          ))}
        </ul>
        <DataTable label={tr("Bulletins simulés", "Simulated payslips")} desktopOnly>
          <thead>
            <tr>
              <th scope="col">{tr("Matricule", "Staff number")}</th>
              <th scope="col">{tr("Nom", "Name")}</th>
              <th scope="col" className="text-right">{tr("Brut", "Gross")}</th>
              <th scope="col" className="text-right">{tr("CNSS salariale", "Employee CNSS")}</th>
              <th scope="col" className="text-right">RTS</th>
              <th scope="col" className="text-right">{tr("Net à payer", "Net payable")}</th>
              <th scope="col" className="text-right">{tr("Coût employeur", "Employer cost")}</th>
              <th scope="col" className="text-right">{tr("Avertissements", "Warnings")}</th>
            </tr>
          </thead>
          <tbody>
            {slips.items.map(slip => (
              <tr key={slip.id}>
                <td><Link href={`${base}/bulletins/${slip.id}`} className="text-primary font-medium underline-offset-4 hover:underline">{slip.matricule}</Link></td>
                <td>{slip.full_name}</td>
                <td className="text-right tabular-nums">{money(slip.gross)}</td>
                <td className="text-right tabular-nums">{money(slip.cnss_employee)}</td>
                <td className="text-right tabular-nums">{money(slip.rts)}</td>
                <td className="text-right tabular-nums">{money(slip.net_payable)}</td>
                <td className="text-right tabular-nums">{money(slip.employer_cost)}</td>
                <td className="text-right tabular-nums">{slip.warnings.length}</td>
              </tr>
            ))}
          </tbody>
        </DataTable>
        {slips.total > PAGE && (
          <nav className="mt-3 flex gap-3 text-sm" aria-label={tr("Pagination", "Pagination")}>
            {offset > 0 && <Link href={`${self}?debut=${Math.max(0, offset - PAGE)}`} className="text-primary underline-offset-4 hover:underline">{tr("Précédent", "Previous")}</Link>}
            {offset + PAGE < slips.total && <Link href={`${self}?debut=${offset + PAGE}`} className="text-primary underline-offset-4 hover:underline">{tr("Suivant", "Next")}</Link>}
          </nav>
        )}
      </section>

      <div className="mt-6 grid gap-4">
        <PayrollChecks checks={run.checks} locale={locale} money={money} />
        <section className="rounded-xl border p-4" aria-labelledby="apercu">
          <h2 id="apercu" className="mb-1 font-semibold">{tr("Aperçu de l'écriture de paie", "Payroll entry preview")}</h2>
          <p className="text-muted-foreground mb-3 text-sm">{tr("Lecture seule : aucune écriture ni brouillon n'est créé. Comptes suggérés par leur racine SYSCOHADA, à valider par un expert-comptable guinéen.", "Read-only: no entry or draft is created. Accounts suggested by their SYSCOHADA root, to be validated by a Guinean chartered accountant.")}</p>
          <ul className="space-y-2 sm:hidden">
            {proposal.lines.map(line => (
              <li key={line.code} className="rounded-lg border p-3 text-sm">
                <p className="font-medium">{line.account_root ?? tr("Compte à déterminer", "Account to be determined")} {line.account_label}</p>
                <p className="text-muted-foreground">{label(PROPOSAL_LINES, line.code, locale)}</p>
                <p className="tabular-nums">{line.debit === "0" ? `${tr("Crédit", "Credit")} : ${money(line.credit)}` : `${tr("Débit", "Debit")} : ${money(line.debit)}`}</p>
              </li>
            ))}
            <li className="p-1 text-sm font-semibold tabular-nums">{tr("Total débit = total crédit", "Total debit = total credit")} : {money(proposal.total_debit)}</li>
          </ul>
          <DataTable label={tr("Aperçu de l'écriture de paie", "Payroll entry preview")} desktopOnly>
            <thead>
              <tr>
                <th scope="col">{tr("Compte suggéré", "Suggested account")}</th>
                <th scope="col">{tr("Nature", "Description")}</th>
                <th scope="col" className="text-right">{tr("Débit", "Debit")}</th>
                <th scope="col" className="text-right">{tr("Crédit", "Credit")}</th>
              </tr>
            </thead>
            <tbody>
              {proposal.lines.map(line => (
                <tr key={line.code}>
                  <td>{line.account_root ?? tr("À déterminer", "To be determined")} {line.account_label}</td>
                  <td>{label(PROPOSAL_LINES, line.code, locale)}</td>
                  <td className="text-right tabular-nums">{line.debit === "0" ? "" : money(line.debit)}</td>
                  <td className="text-right tabular-nums">{line.credit === "0" ? "" : money(line.credit)}</td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr className="font-semibold">
                <th scope="row" colSpan={2} className="text-left">{tr("Total", "Total")}</th>
                <td className="text-right tabular-nums">{money(proposal.total_debit)}</td>
                <td className="text-right tabular-nums">{money(proposal.total_credit)}</td>
              </tr>
            </tfoot>
          </DataTable>
        </section>

        {writable && run.status !== "CANCELLED" && (
          <section className="rounded-xl border p-4" aria-labelledby="annulation">
            <h2 id="annulation" className="mb-3 font-semibold">{tr("Annuler ce lot", "Cancel this run")}</h2>
            <ActionForm
              action={cancelRunAction.bind(null, companyId, runId, run.revision, english)}
              submitLabel={tr("Annuler le lot", "Cancel run")}
              pendingLabel={t.common.pending}
              variant="destructive"
              confirm={tr("Annuler définitivement ce lot ? Il restera consultable et le mois pourra être repris dans un nouveau lot.", "Cancel this run permanently? It will remain viewable and the month can be prepared again in a new run.")}
            >
              <Field name="reason" label={tr("Motif d'annulation", "Cancellation reason")} required minLength={3} maxLength={500} />
            </ActionForm>
          </section>
        )}
      </div>
    </>
  );
}
