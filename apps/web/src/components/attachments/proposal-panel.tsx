import { ActionForm } from "@/components/forms/action-form";
import { InlineAction } from "@/components/forms/inline-action";
import { applyAiProposalAction, requestAiProposalAction } from "@/lib/actions/attachments";
import { amountInputValue } from "@/lib/amounts";
import { api } from "@/lib/api/server";
import { engineOfModel } from "@/lib/ai-engine";
import { getAiEngine, getCompany, getGuidedOptions, getModuleCapabilities } from "@/lib/dal";
import { currencyDecimals, formatMoney } from "@/lib/format";
import { en } from "@/lib/i18n/en";
import { fr } from "@/lib/i18n/fr";

import { ReadingAutoRefresh } from "./reading-auto-refresh";

const SELECT = "border-input bg-background h-9 rounded-md border px-3 text-sm";

/**
 * Proposition d'écriture de l'assistant IA (lot 7B), affichée sous une lecture réussie.
 * La proposition pré-remplit un formulaire : rien n'est enregistré tant que la personne
 * ne l'a pas relu et confirmé ; une écriture validée n'est jamais modifiée.
 */
export async function ProposalPanel({ companyId, attachmentId, canWrite, posted, english }: {
  companyId: string;
  attachmentId: string;
  canWrite: boolean;
  posted: boolean;
  english: boolean;
}) {
  const tr = (fr: string, en: string) => english ? en : fr;
  const locale = english ? "en" : "fr";
  const capabilities = await getModuleCapabilities(companyId);
  if (!capabilities.some((c) => c.module === "ai" && c.configured_status === "enabled")) return null;

  const [{ data, response }, company, engine] = await Promise.all([
    (await api()).GET("/api/v1/companies/{company_id}/attachments/{attachment_id}/ai-proposal", {
      params: { path: { company_id: companyId, attachment_id: attachmentId } },
    }),
    getCompany(companyId),
    getAiEngine(),
  ]);
  const engineNames = english ? en.aiEngine : fr.aiEngine;
  // Une proposition déjà rédigée nomme le moteur qui l'a produite, pas le moteur actuel.
  const currentName = engineNames[engine];
  const authorName = engineNames[engineOfModel(data?.model) ?? engine];
  if (!response.ok && response.status !== 404) {
    return <p className="text-muted-foreground text-xs">{tr("Proposition indisponible.", "Proposal unavailable.")}</p>;
  }
  const currency = company.company.currency;
  const decimals = currencyDecimals(currency);
  const proposal = data?.status === "succeeded" ? data.proposal : null;
  const editable = canWrite && !posted && proposal !== null && !data?.applied_at;
  const options = editable ? await getGuidedOptions(companyId) : null;
  const natures = options?.natures.CHARGE ?? [];
  const money = (value: string | null | undefined) =>
    value ? formatMoney(BigInt(value), currency, locale) : "—";

  return (
    <section className="w-full min-w-0 space-y-2 border-t pt-2" aria-label={tr("Proposition de l'assistant IA", "AI assistant proposal")}>
      <p className="font-medium">{tr("Proposition d'écriture (assistant IA)", "Entry proposal (AI assistant)")}</p>
      <p className="text-muted-foreground text-xs">
        {tr(
          `Rédigée par l'assistant IA (${authorName}) à partir du seul texte reconnu. À relire : rien n'est enregistré sans votre confirmation.`,
          `Drafted by the AI assistant (${authorName}) from the recognized text only. Review it: nothing is saved without your confirmation.`,
        )}
      </p>
      {data?.status === "pending" && (
        <p role="status">
          {tr("Proposition en cours… elle s'affiche automatiquement.", "Proposal in progress… it will appear automatically.")}
          <ReadingAutoRefresh />
        </p>
      )}
      {data?.status === "failed" && (
        <p role="status">{tr("La proposition a échoué", "The proposal failed")} ({data.error_code}).</p>
      )}
      {proposal && (
        <div className="space-y-2">
          <dl className="grid gap-x-4 gap-y-1 sm:grid-cols-[max-content_1fr] sm:items-baseline">
            <dt className="text-muted-foreground">{tr("Fournisseur", "Supplier")}</dt>
            <dd>{proposal.supplier_name ?? "—"}</dd>
            <dt className="text-muted-foreground">{tr("Total TTC", "Total incl. VAT")}</dt>
            <dd className="font-medium tabular-nums">{money(proposal.amount)}</dd>
            <dt className="text-muted-foreground">{tr("Dont TVA lue", "VAT read")}</dt>
            <dd className="tabular-nums">{money(proposal.amount_vat)}</dd>
            <dt className="text-muted-foreground">{tr("Confiance", "Confidence")}</dt>
            <dd>{{ high: tr("élevée", "high"), medium: tr("moyenne", "medium"), low: tr("faible", "low") }[proposal.confidence]}</dd>
          </dl>
          {proposal.explanation && <p className="text-muted-foreground text-xs">{proposal.explanation}</p>}
          {proposal.checks.length > 0 && (
            <ul className="list-disc space-y-0.5 pl-5 text-xs text-amber-800 dark:text-amber-300" aria-label={tr("Points à vérifier", "Points to check")}>
              {proposal.checks.map((check) => <li key={check.code}>{check.message}</li>)}
            </ul>
          )}
          {data?.applied_at && (
            <p role="status" className="text-xs">{tr("Proposition appliquée au brouillon.", "Proposal applied to the draft.")}</p>
          )}
        </div>
      )}
      {editable && options && proposal && (
        <details className="rounded-md border p-3">
          <summary className="cursor-pointer font-medium">{tr("Relire et appliquer au brouillon", "Review and apply to the draft")}</summary>
          <ActionForm
            action={applyAiProposalAction.bind(null, companyId, attachmentId, decimals)}
            submitLabel={tr("Appliquer au brouillon", "Apply to the draft")}
            pendingLabel={tr("Application…", "Applying…")}
            confirm={tr("Remplacer les lignes du brouillon par cette écriture ?", "Replace the draft lines with this entry?")}
            className="mt-3"
          >
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="flex flex-col gap-1.5 text-sm">
                {tr("Opération", "Operation")}
                <select name="operation" required defaultValue={proposal.operation ?? ""} className={SELECT}>
                  <option value="" disabled>—</option>
                  <option value="FACTURE_FOURNISSEUR">{tr("Facture fournisseur (à payer)", "Supplier invoice (to pay)")}</option>
                  <option value="ACHAT_COMPTANT">{tr("Dépense payée", "Paid expense")}</option>
                </select>
              </label>
              <label className="flex flex-col gap-1.5 text-sm">
                {tr("Date", "Date")}
                <input type="date" name="entry_date" required defaultValue={proposal.entry_date ?? ""} className={SELECT} />
              </label>
              <label className="flex flex-col gap-1.5 text-sm">
                {tr(`Montant TTC (${currency})`, `Amount incl. VAT (${currency})`)}
                <input name="amount" inputMode="decimal" required defaultValue={proposal.amount ? amountInputValue(proposal.amount, decimals) : ""} className={SELECT} />
              </label>
              <label className="flex flex-col gap-1.5 text-sm">
                {tr("Nature de la dépense", "Expense type")}
                <select
                  name="nature_account_id"
                  required
                  defaultValue={natures.find((n) => n.code === proposal.nature_code)?.account.id ?? ""}
                  className={SELECT}
                >
                  <option value="" disabled>—</option>
                  {natures.map((n) => (
                    <option key={n.code} value={n.account.id}>{english ? n.label_en : n.label} ({n.account.number})</option>
                  ))}
                </select>
              </label>
              <label className="flex flex-col gap-1.5 text-sm">
                {tr("Fournisseur (facture)", "Supplier (invoice)")}
                <select name="party_account_id" defaultValue={options.party_accounts.FOURNISSEUR?.length === 1 ? options.party_accounts.FOURNISSEUR[0]?.id : ""} className={SELECT}>
                  <option value="">—</option>
                  {(options.party_accounts.FOURNISSEUR ?? []).map((a) => (
                    <option key={a.id} value={a.id}>{a.number} — {a.label}</option>
                  ))}
                </select>
              </label>
              <label className="flex flex-col gap-1.5 text-sm">
                {tr("Payée par (dépense payée)", "Paid from (paid expense)")}
                <select name="treasury_account_id" defaultValue="" className={SELECT}>
                  <option value="">—</option>
                  {options.treasury_accounts.map((a) => (
                    <option key={a.id} value={a.id}>{a.number} — {a.label}</option>
                  ))}
                </select>
              </label>
              <label className="flex flex-col gap-1.5 text-sm sm:col-span-2">
                {tr("Libellé", "Label")}
                <input name="label" maxLength={200} defaultValue={proposal.label ?? ""} className={SELECT} />
              </label>
              <label className="flex flex-col gap-1.5 text-sm">
                {tr("Référence de la pièce", "Document reference")}
                <input name="reference" maxLength={60} defaultValue={proposal.reference ?? ""} className={SELECT} />
              </label>
              <label className="flex items-center gap-2 self-end text-sm">
                <input type="checkbox" name="vat_included" defaultChecked={proposal.vat_included} className="size-4" />
                {tr("TVA déductible incluse (taux du dossier)", "Deductible VAT included (dossier rate)")}
              </label>
            </div>
            <p className="text-muted-foreground text-xs">
              {tr(
                "La TVA est recalculée avec le taux paramétré du dossier. Correspondances à valider par un expert-comptable guinéen.",
                "VAT is recomputed with the dossier's configured rate. Mappings to be validated by a Guinean chartered accountant.",
              )}
            </p>
          </ActionForm>
        </details>
      )}
      {canWrite && !posted && (!data || data.status === "failed") && (
        <InlineAction
          action={requestAiProposalAction.bind(null, companyId, attachmentId, english)}
          label={data?.status === "failed" ? tr("Réessayer la proposition", "Retry proposal") : tr("Proposer l'écriture (IA)", "Propose the entry (AI)")}
          pendingLabel={tr("Demande en cours…", "Requesting…")}
          confirm={tr(
            `Envoyer le texte reconnu de cette pièce à l'assistant IA (${currentName}) ? L'image n'est pas transmise.`,
            `Send this document's recognized text to the AI assistant (${currentName})? The image is not sent.`,
          )}
          showSuccess
        />
      )}
    </section>
  );
}
