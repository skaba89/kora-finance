import Link from "next/link";
import { Download } from "lucide-react";

import { RuleStatusBadge } from "@/components/fiscal/rule-status-badge";
import { ActionForm } from "@/components/forms/action-form";
import { Field, SelectField } from "@/components/forms/field";
import { InlineAction } from "@/components/forms/inline-action";
import { PageHeader } from "@/components/page-header";
import { PayrollChecks } from "@/components/payroll/checks";
import { SimulationBanner } from "@/components/payroll/simulation-banner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { addItemAction, removeItemAction } from "@/lib/actions/payroll";
import { api, read } from "@/lib/api/server";
import { payslipExportHref } from "@/lib/exports";
import { formatRate } from "@/lib/format";
import { CONTRACT_KINDS, ITEM_KINDS, RUN_STATUSES, WARNINGS, label, monthLabel, options } from "@/lib/payroll";
import { payrollPage } from "@/lib/payroll-access";

export default async function PayslipPage({ params }: PageProps<"/[lang]/dossiers/[companyId]/paie/bulletins/[slipId]">) {
  const { companyId, slipId } = await params;
  const { tr, english, locale, money, writable, base, t, currency } = await payrollPage(companyId, slipId);
  const slip = await read((await api()).GET("/api/v1/companies/{company_id}/payroll/payslips/{slip_id}", {
    params: { path: { company_id: companyId, slip_id: slipId } },
  }));
  const editable = writable && slip.run_status === "DRAFT";
  const rate = (code: string) => {
    const value = slip.rules.find(rule => rule.code === code)?.rate_bp;
    return value == null ? "" : ` (${formatRate(value, locale)})`;
  };
  // Montants affichés tels que figés par l'API : aucun calcul ici.
  const lines: [string, string, boolean?][] = [
    [tr("Salaire de base", "Base salary"), slip.base_salary],
    [tr("Gains variables", "Variable earnings"), slip.gains],
    [tr("Absences", "Absences"), slip.absences],
    [tr("Salaire brut", "Gross pay"), slip.gross, true],
    [`${tr("CNSS salariale", "Employee CNSS")}${rate("CNSS_SALARIE")}`, slip.cnss_employee],
    [tr("Retenue sur salaires (RTS)", "Withholding tax (RTS)"), slip.rts],
    [tr("Net avant avances et retenues", "Net before advances and deductions"), slip.net, true],
    [tr("Avances", "Advances"), slip.advances],
    [tr("Autres retenues", "Other deductions"), slip.other_deductions],
    [tr("Net à payer", "Net payable"), slip.net_payable, true],
    [`${tr("CNSS patronale", "Employer CNSS")}${rate("CNSS_EMPLOYEUR")}`, slip.cnss_employer],
    [`${tr("Versement forfaitaire (VF)", "Flat-rate levy (VF)")}${rate("VF_TAUX")}`, slip.vf],
    [tr("Coût employeur", "Employer cost"), slip.employer_cost, true],
  ];
  const statuses = {
    sourced_official: t.fiscalSimulation.statusOfficial,
    sourced_secondary: t.fiscalSimulation.statusSecondary,
    unverified: t.fiscalSimulation.statusUnverified,
  };
  return (
    <>
      <p className="mb-2 text-sm"><Link href={`${base}/lots/${slip.run_id}`} className="text-primary underline-offset-4 hover:underline">← {tr("Lot de", "Run for")} {monthLabel(slip.period, locale)}</Link></p>
      <PageHeader
        title={`${slip.matricule} — ${slip.full_name}`}
        subtitle={`${tr("Bulletin simulé", "Simulated payslip")} — ${monthLabel(slip.period, locale)} — ${label(CONTRACT_KINDS, slip.contract_kind, locale)}`}
        actions={<Badge variant={slip.run_status === "FINALIZED" ? "default" : "secondary"}>{label(RUN_STATUSES, slip.run_status, locale)}</Badge>}
      />
      <SimulationBanner english={english} />
      <div className="mb-4">
        <Button asChild variant="outline" size="sm">
          <a href={payslipExportHref(companyId, slipId)} download><Download aria-hidden className="size-4" />{tr("Bulletin PDF", "Payslip PDF")}</a>
        </Button>
      </div>

      {slip.warnings.length > 0 && (
        <section className="mb-4 rounded-xl border p-4" aria-labelledby="avertissements">
          <h2 id="avertissements" className="mb-2 font-semibold">{tr("Avertissements", "Warnings")}</h2>
          <ul className="list-disc space-y-1 pl-5 text-sm">{slip.warnings.map(code => <li key={code} data-warning={code}>{label(WARNINGS, code, locale)}</li>)}</ul>
        </section>
      )}

      <section className="rounded-xl border p-4" aria-labelledby="detail">
        <h2 id="detail" className="mb-2 font-semibold">{tr("Détail du calcul", "Calculation detail")}</h2>
        <dl className="divide-y">
          {lines.map(([name, value, strong]) => (
            <div key={name} className={`flex flex-wrap justify-between gap-x-4 py-2 ${strong ? "font-semibold" : ""}`}>
              <dt>{name}</dt>
              <dd className="tabular-nums">{money(value)}</dd>
            </div>
          ))}
        </dl>
      </section>

      <section className="mt-4 rounded-xl border p-4" aria-labelledby="elements">
        <h2 id="elements" className="mb-2 font-semibold">{tr("Éléments variables du mois", "Variable items for the month")}</h2>
        {slip.items.length === 0 ? <p className="text-muted-foreground text-sm">{tr("Aucun élément variable.", "No variable item.")}</p> : (
          <ul className="space-y-2">
            {slip.items.map(item => (
              <li key={item.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border p-3 text-sm">
                <span className="min-w-0 wrap-anywhere"><span className="font-medium">{label(ITEM_KINDS, item.kind, locale)}</span>{item.label === ITEM_KINDS[item.kind][0] ? "" : ` — ${item.label}`}</span>
                <span className="font-semibold tabular-nums">{money(item.amount)}</span>
                {editable && (
                  <InlineAction
                    action={removeItemAction.bind(null, companyId, slipId, item.id, english)}
                    label={tr("Retirer", "Remove")}
                    pendingLabel={t.common.pending}
                    confirm={tr("Retirer cet élément ?", "Remove this item?")}
                  />
                )}
              </li>
            ))}
          </ul>
        )}
        {editable && (
          <div className="mt-4">
            <ActionForm action={addItemAction.bind(null, companyId, slipId, english)} submitLabel={tr("Ajouter l'élément", "Add item")} pendingLabel={t.common.pending} resetOnSuccess>
              <div className="grid gap-4 sm:grid-cols-3">
                <SelectField name="kind" label={tr("Nature", "Type")} options={options(ITEM_KINDS, locale)} />
                <Field name="label" label={tr("Libellé (facultatif)", "Description (optional)")} maxLength={200} />
                <Field name="amount" label={`${tr("Montant", "Amount")} (${currency})`} inputMode="numeric" required autoComplete="off" />
              </div>
              <p className="text-muted-foreground text-xs">{tr("Saisie en montant, sans taux ni exonération : les gains entrent dans le brut, l'absence le diminue, l'avance et les autres retenues diminuent le net à payer. À valider par un expert-comptable guinéen.", "Entered as an amount, with no rate or exemption: earnings increase gross pay, absences reduce it, advances and other deductions reduce the net payable. To be validated by a Guinean chartered accountant.")}</p>
            </ActionForm>
          </div>
        )}
      </section>

      <div className="mt-4 grid gap-4">
        <PayrollChecks checks={slip.checks} locale={locale} money={money} />
        <section className="rounded-xl border p-4" aria-labelledby="regles">
          <h2 id="regles" className="mb-2 font-semibold">{tr("Règles figées dans ce bulletin", "Rules frozen in this payslip")}</h2>
          <ul className="space-y-2 text-sm">
            {slip.rules.map(rule => (
              <li key={rule.code} className="flex flex-wrap items-center gap-2">
                <RuleStatusBadge status={rule.status} label={statuses[rule.status]} />
                <span className="font-medium">{rule.code}</span>
                <span>{rule.label}</span>
                <a href={rule.source_url} target="_blank" rel="noreferrer" className="text-primary wrap-anywhere underline-offset-4 hover:underline">{rule.source_title}{["", "—"].includes(rule.source_article) ? "" : ` — ${rule.source_article}`}</a>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </>
  );
}
