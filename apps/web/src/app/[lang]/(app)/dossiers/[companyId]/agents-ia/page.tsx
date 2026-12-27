import type { Metadata } from "next";
import Link from "next/link";

import { AgentProposalContent } from "@/components/agents/agent-proposal-content";
import { AgentsStatusPanel } from "@/components/agents/agents-status-panel";
import { ActionForm } from "@/components/forms/action-form";
import { PageHeader } from "@/components/page-header";
import {
  approveAgentProposalAction,
  cancelAgentRunAction,
  rejectAgentProposalAction,
  setAgentPausedAction,
} from "@/lib/actions/ai-agents";
import type { components } from "@/lib/api/schema";
import { can, getAgentProposals, getAgentRuns, getAgentStates, getAgentsStatus, getCompany, getModuleCapabilities } from "@/lib/dal";
import { formatDateTime } from "@/lib/format";
import { interpolate } from "@/lib/i18n/interpolate";
import { getDictionary } from "@/lib/i18n/server";

type Proposal = components["schemas"]["AgentProposalOut"];
type Run = components["schemas"]["AgentRunOut"];

const TERMINAL: ReadonlySet<Run["status"]> = new Set(["SUCCEEDED", "FAILED", "CANCELLED"]);
// Natures sans effet à l'approbation (tâches et rapports internes A06–A08).
const INFORMATIONAL: ReadonlySet<string> = new Set(["relances_a_faire", "rapport_daf", "controle_qualite"]);

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getDictionary();
  return { title: t.aiAgents.title };
}

/**
 * Revue humaine des agents IA (A03c, A10) : propositions à décider, catalogue des agents
 * et dernières exécutions. Les natures connues (A05–A08) ont une vue lisible et leur
 * effet écrit sur la carte ; les autres restent en contenu brut, jamais interprété. Les
 * boutons ne sont qu'une commodité : le serveur revérifie tout à la décision.
 */
export default async function AiAgentsPage({ params }: PageProps<"/[lang]/dossiers/[companyId]/agents-ia">) {
  const { companyId } = await params;
  const [{ t, locale }, company, capabilities] = await Promise.all([
    getDictionary(),
    getCompany(companyId),
    getModuleCapabilities(companyId),
  ]);
  const a = t.aiAgents;
  const enabled = capabilities.some((row) => row.module === "ai" && row.configured_status === "enabled");
  if (!enabled) {
    return (
      <>
        <PageHeader title={a.title} />
        <p className="text-muted-foreground text-sm" role="status">{a.disabled}</p>
      </>
    );
  }
  const [pending, rejected, runs, states, health] = await Promise.all([
    getAgentProposals(companyId),
    getAgentProposals(companyId, "REJECTED", 10),
    getAgentRuns(companyId),
    getAgentStates(companyId),
    getAgentsStatus(companyId),
  ]);
  const stateOf = new Map(states.map((state) => [state.agent, state]));
  const canCancel = can(company, "entries:write");

  const proposalCard = (proposal: Proposal) => {
    const decides = can(company, proposal.required_permission);
    return (
      <li key={proposal.id} className="space-y-3 rounded-lg border p-4">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <p className="font-medium">{proposal.kind}</p>
          <p className="text-muted-foreground text-xs">
            {interpolate(a.created, { date: formatDateTime(proposal.created_at, locale) })}
          </p>
        </div>
        <p className="text-muted-foreground text-xs">
          {a.tool} <span className="font-mono">{proposal.tool}</span>
        </p>
        {proposal.kind in a.effects ? (
          <p className="rounded-md bg-info/5 p-2 text-info text-xs">
            {a.effects[proposal.kind as keyof typeof a.effects]}
          </p>
        ) : null}
        <AgentProposalContent
          kind={proposal.kind}
          payload={proposal.payload}
          companyId={companyId}
          currency={company.company.currency}
          locale={locale}
          view={a.view}
        />
        {proposal.approvals_required === 2 ? (
          <p className="text-info text-xs">
            {proposal.first_approver_user_id ? a.firstApproverDone : a.twoApprovals}
          </p>
        ) : null}
        {decides ? (
          <div className="flex flex-wrap gap-2">
            <ActionForm
              action={approveAgentProposalAction.bind(null, companyId, proposal.id)}
              submitLabel={INFORMATIONAL.has(proposal.kind) ? a.acknowledge : a.approve}
              pendingLabel={t.common.pending}
            />
            <ActionForm
              action={rejectAgentProposalAction.bind(null, companyId, proposal.id)}
              submitLabel={a.reject}
              pendingLabel={t.common.pending}
              variant="outline"
              confirm={a.rejectConfirm}
              className="flex flex-col gap-2"
            >
              <label htmlFor={`motif-${proposal.id}`} className="text-muted-foreground text-xs">
                {a.rejectReason}
              </label>
              <textarea
                id={`motif-${proposal.id}`}
                name="reason"
                maxLength={500}
                rows={2}
                className="border-input bg-background focus-visible:ring-ring/50 rounded-md border px-3 py-2 text-sm outline-none focus-visible:ring-3"
              />
            </ActionForm>
          </div>
        ) : (
          <p className="text-muted-foreground text-xs">{a.readOnly}</p>
        )}
      </li>
    );
  };

  const runRow = (run: Run) => (
    <li key={run.id} className="flex flex-col gap-2 rounded-lg border p-3 text-sm sm:flex-row sm:items-center sm:justify-between">
      <div className="space-y-1">
        <p>
          <span className="font-medium">{run.agent}</span>{" "}
          <span className="text-muted-foreground font-mono text-xs">v{run.agent_version}</span> ·{" "}
          <span>{a.statuses[run.status]}</span>
          {run.pending_proposals > 0 ? (
            <span className="text-info"> · {interpolate(a.waiting, { n: String(run.pending_proposals) })}</span>
          ) : null}
        </p>
        <p className="text-muted-foreground text-xs">
          {formatDateTime(run.created_at, locale)} ·{" "}
          {interpolate(a.attempts, { used: String(run.attempts), max: String(run.max_attempts) })} ·{" "}
          {interpolate(a.steps, { used: String(run.steps_used), max: String(run.max_steps) })}
        </p>
        {run.last_error_code ? (
          <p className="text-warning text-xs">{interpolate(a.error, { code: run.last_error_code })}</p>
        ) : null}
        {run.entry_id ? (
          <Link
            href={`/dossiers/${companyId}/ecritures/${run.entry_id}`}
            className="text-xs underline-offset-4 hover:underline"
          >
            {run.status === "WAITING_REVIEW" ? a.reviewEntry : a.openEntry}
          </Link>
        ) : null}
      </div>
      {canCancel && !TERMINAL.has(run.status) ? (
        <ActionForm
          action={cancelAgentRunAction.bind(null, companyId, run.id)}
          submitLabel={a.cancel}
          pendingLabel={t.common.pending}
          variant="outline"
          confirm={a.cancelConfirm}
        />
      ) : null}
    </li>
  );

  return (
    <>
      <PageHeader title={a.title} subtitle={a.subtitle} />
      <p className="mb-4 rounded-lg border bg-info/5 p-3 text-info text-sm">{a.notice}</p>
      <AgentsStatusPanel status={health} locale={locale} view={a.status} />
      <section aria-labelledby="propositions-titre" className="mb-8">
        <h2 id="propositions-titre" className="mb-2 font-medium">{a.pendingTitle}</h2>
        {pending.items.length === 0 ? (
          <p className="rounded-xl border border-dashed p-6 text-center text-muted-foreground text-sm" role="status">
            {a.noPending}
          </p>
        ) : (
          <ol className="space-y-3">{pending.items.map(proposalCard)}</ol>
        )}
      </section>
      {rejected.items.length ? (
        <section aria-labelledby="rejets-titre" className="mb-8">
          <h2 id="rejets-titre" className="mb-2 font-medium">{a.rejectedTitle}</h2>
          <ul className="space-y-2 text-sm">
            {rejected.items.map((proposal) => (
              <li key={proposal.id} className="rounded-lg border p-3">
                <p className="flex flex-wrap items-baseline justify-between gap-2">
                  <span className="font-medium">{proposal.kind}</span>
                  {proposal.decided_at ? (
                    <span className="text-muted-foreground text-xs">
                      {interpolate(a.rejectedOn, { date: formatDateTime(proposal.decided_at, locale) })}
                    </span>
                  ) : null}
                </p>
                <p className="whitespace-pre-wrap break-words text-muted-foreground text-xs">
                  {proposal.decision_reason ?? a.noReason}
                </p>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      <section aria-labelledby="catalogue-titre" className="mb-8">
        <h2 id="catalogue-titre" className="mb-2 font-medium">{a.catalogueTitle}</h2>
        <p className="mb-3 text-muted-foreground text-sm">{a.catalogueNotice}</p>
        <ul className="grid gap-2 sm:grid-cols-2">
          {a.catalogue.map((agent) => (
            <li key={agent.name} className="space-y-1 rounded-lg border p-3 text-sm">
              <p className="font-medium">{agent.name}</p>
              <p className="text-muted-foreground text-xs">
                {a.catalogueTrigger} : {agent.trigger} · {a.catalogueChoice} : {agent.choice}
              </p>
              <p className="text-xs">
                {a.catalogueEffect} : {agent.effect}
              </p>
              {(() => {
                const state = stateOf.get(agent.agent);
                if (!state) return <p className="text-muted-foreground text-xs">{a.agentUnavailable}</p>;
                return (
                  <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                    <p className={state.paused ? "text-warning text-xs" : "text-muted-foreground text-xs"} role="status">
                      {state.paused && state.paused_at
                        ? interpolate(a.pausedSince, { date: formatDateTime(state.paused_at, locale) })
                        : a.notPaused}
                    </p>
                    {canCancel ? (
                      <ActionForm
                        action={setAgentPausedAction.bind(null, companyId, agent.agent, !state.paused)}
                        submitLabel={state.paused ? a.resume : a.pause}
                        pendingLabel={t.common.pending}
                        variant="outline"
                      />
                    ) : null}
                  </div>
                );
              })()}
            </li>
          ))}
        </ul>
      </section>
      <section aria-labelledby="executions-titre">
        <h2 id="executions-titre" className="mb-2 font-medium">{a.runsTitle}</h2>
        {runs.items.length === 0 ? (
          <p className="rounded-xl border border-dashed p-6 text-center text-muted-foreground text-sm" role="status">
            {a.noRuns}
          </p>
        ) : (
          <ol className="space-y-2">{runs.items.map(runRow)}</ol>
        )}
      </section>
    </>
  );
}
