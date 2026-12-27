"use server";

import { refresh } from "next/cache";

import { api } from "@/lib/api/server";
import { actionDictionary, failure } from "@/lib/actions/support";
import type { ActionState } from "./state";

/**
 * Revue humaine des agents IA (A03c). Le serveur décide de tout : permission portée par
 * la proposition, objet inchangé depuis la proposition, double contrôle, module actif.
 * Approuver n'applique rien par soi-même ; le navigateur ne fait que transmettre le clic.
 */
export async function approveAgentProposalAction(
  companyId: string,
  proposalId: string,
  _: ActionState,
  __: FormData,
): Promise<ActionState> {
  const { data, error, response } = await (await api()).POST(
    "/api/v1/companies/{company_id}/ai/agent-proposals/{proposal_id}/approve",
    { params: { path: { company_id: companyId, proposal_id: proposalId } } },
  );
  if (!response.ok || !data) return failure(error);
  const t = (await actionDictionary()).aiAgents;
  refresh();
  if (data.awaiting_second_approval) return { status: "success", message: t.firstApproval };
  if (data.proposal.status === "STALE") return { status: "error", message: t.staleNow };
  return { status: "success", message: t.approved };
}

export async function rejectAgentProposalAction(
  companyId: string,
  proposalId: string,
  _: ActionState,
  formData: FormData,
): Promise<ActionState> {
  // Motif facultatif : vide = sans motif ; longueur revérifiée par l'API (500 au plus).
  const raw = formData.get("reason");
  const reason = typeof raw === "string" ? raw.trim() : "";
  const { error, response } = await (await api()).POST(
    "/api/v1/companies/{company_id}/ai/agent-proposals/{proposal_id}/reject",
    {
      params: { path: { company_id: companyId, proposal_id: proposalId } },
      body: reason ? { reason } : {},
    },
  );
  if (!response.ok) return failure(error);
  const t = (await actionDictionary()).aiAgents;
  refresh();
  return { status: "success", message: t.rejected };
}

export async function cancelAgentRunAction(
  companyId: string,
  runId: string,
  _: ActionState,
  __: FormData,
): Promise<ActionState> {
  const { error, response } = await (await api()).POST(
    "/api/v1/companies/{company_id}/ai/agent-runs/{run_id}/cancel",
    { params: { path: { company_id: companyId, run_id: runId } } },
  );
  if (!response.ok) return failure(error);
  const t = (await actionDictionary()).aiAgents;
  refresh();
  return { status: "success", message: t.cancelled };
}

/** Pause ou reprise d'un agent pour le dossier (A10b) ; le serveur vérifie le droit. */
export async function setAgentPausedAction(
  companyId: string,
  agent: string,
  paused: boolean,
  _: ActionState,
  __: FormData,
): Promise<ActionState> {
  const path = { company_id: companyId, agent };
  const client = await api();
  const { error, response } = paused
    ? await client.POST("/api/v1/companies/{company_id}/ai/agents/{agent}/pause", { params: { path } })
    : await client.POST("/api/v1/companies/{company_id}/ai/agents/{agent}/resume", { params: { path } });
  if (!response.ok) return failure(error);
  const t = (await actionDictionary()).aiAgents;
  refresh();
  return { status: "success", message: paused ? t.pausedDone : t.resumedDone };
}
