import { afterEach, describe, expect, it, vi } from "vitest";

import { fr } from "@/lib/i18n/fr";
import { form, IDLE, nextHeadersMock, stubApi } from "@/test/server-actions";

vi.mock("next/headers", () => nextHeadersMock());
vi.mock("next/cache", () => ({ refresh: vi.fn(), revalidatePath: vi.fn() }));

const actions = await import("./ai-partners");
const g = fr.aiPartners;

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("fiche tiers depuis un texte collé (7I)", () => {
  it("envoie le texte et annonce l'analyse", async () => {
    const sent = stubApi(() => ({ status: 202, body: {} }));
    expect(await actions.createAiPartnerDraftAction("c1", IDLE, form({ text: "Diallo Import, Kaloum" }))).toEqual({
      status: "success",
      message: g.asked,
    });
    expect(sent[0]?.path).toBe("/api/v1/companies/c1/ai/partner-drafts");
    expect(sent[0]?.body).toEqual({ text: "Diallo Import, Kaloum" });
  });

  it("assistant indisponible ou refus du serveur", async () => {
    stubApi(() => ({ status: 503, body: { detail: "IA désactivée." } }));
    expect(await actions.createAiPartnerDraftAction("c1", IDLE, form({ text: "x" }))).toEqual({
      status: "error",
      message: g.unavailable,
    });
    stubApi(() => ({ status: 403, body: { detail: "Module désactivé." } }));
    expect(await actions.createAiPartnerDraftAction("c1", IDLE, form({ text: "x" }))).toEqual({
      status: "error",
      message: "Module désactivé.",
      errors: [],
    });
  });
});
