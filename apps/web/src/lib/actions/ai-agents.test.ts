import { afterEach, describe, expect, it, vi } from "vitest";

import { fr } from "@/lib/i18n/fr";
import { form, IDLE, nextHeadersMock, stubApi } from "@/test/server-actions";

vi.mock("next/headers", () => nextHeadersMock());
vi.mock("next/cache", () => ({ refresh: vi.fn(), revalidatePath: vi.fn() }));

const agents = await import("./ai-agents");
const C = "c1";
const base = `/api/v1/companies/${C}/ai`;
const a = fr.aiAgents;

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("revue humaine des agents (A03c, A10)", () => {
  it("approbation : succès, première approbation, ou proposition périmée", async () => {
    const proposal = (status: string) => ({ proposal: { status }, awaiting_second_approval: false });
    stubApi(() => ({ status: 200, body: proposal("APPROVED") }));
    expect(await agents.approveAgentProposalAction(C, "p1", IDLE, form({}))).toEqual({ status: "success", message: a.approved });
    stubApi(() => ({ status: 200, body: { ...proposal("PENDING"), awaiting_second_approval: true } }));
    expect(await agents.approveAgentProposalAction(C, "p1", IDLE, form({}))).toEqual({ status: "success", message: a.firstApproval });
    stubApi(() => ({ status: 200, body: proposal("STALE") }));
    expect(await agents.approveAgentProposalAction(C, "p1", IDLE, form({}))).toEqual({ status: "error", message: a.staleNow });
    stubApi(() => ({ status: 403, body: { detail: "Droit insuffisant." } }));
    expect(await agents.approveAgentProposalAction(C, "p1", IDLE, form({}))).toEqual({
      status: "error",
      message: "Droit insuffisant.",
      errors: [],
    });
  });

  it("rejet : motif sans espaces superflus, ou corps vide sans motif", async () => {
    const sent = stubApi();
    expect(await agents.rejectAgentProposalAction(C, "p1", IDLE, form({ reason: "  Déjà rapproché.  " }))).toEqual({
      status: "success",
      message: a.rejected,
    });
    await agents.rejectAgentProposalAction(C, "p1", IDLE, form({ reason: "   " }));
    await agents.rejectAgentProposalAction(C, "p1", IDLE, new FormData());
    expect(sent.map((r) => r.body)).toEqual([{ reason: "Déjà rapproché." }, {}, {}]);
    expect(sent[0]?.path).toBe(`${base}/agent-proposals/p1/reject`);
  });

  it("annulation d'une exécution ; pause et reprise d'un agent", async () => {
    const sent = stubApi();
    expect(await agents.cancelAgentRunAction(C, "r1", IDLE, form({}))).toEqual({ status: "success", message: a.cancelled });
    expect(await agents.setAgentPausedAction(C, "recouvrement.priorites", true, IDLE, form({}))).toEqual({
      status: "success",
      message: a.pausedDone,
    });
    expect(await agents.setAgentPausedAction(C, "recouvrement.priorites", false, IDLE, form({}))).toEqual({
      status: "success",
      message: a.resumedDone,
    });
    expect(sent.map((r) => r.path)).toEqual([
      `${base}/agent-runs/r1/cancel`,
      `${base}/agents/recouvrement.priorites/pause`,
      `${base}/agents/recouvrement.priorites/resume`,
    ]);
    stubApi(() => ({ status: 404, body: { detail: "Agent inconnu." } }));
    expect(await agents.setAgentPausedAction(C, "x", true, IDLE, form({}))).toEqual({
      status: "error",
      message: "Agent inconnu.",
      errors: [],
    });
  });
});
