import { afterEach, describe, expect, it, vi } from "vitest";

import { fr } from "@/lib/i18n/fr";
import { form, IDLE, nextHeadersMock, stubApi } from "@/test/server-actions";

vi.mock("next/headers", () => nextHeadersMock());
vi.mock("next/cache", () => ({ refresh: vi.fn(), revalidatePath: vi.fn() }));

const { createAiSalesDraftAction, applyAiSalesDraftAction } = await import("./ai-sales");
const { askAiQuestionAction } = await import("./ai-questions");
const { createAiGuidedDraftAction } = await import("./ai-guided");
const { updateAiAutomationAction } = await import("./ai-automation");
const { requestReviewCommentaryAction } = await import("./ai-review");
const base = "/api/v1/companies/c1/ai";
const REFUS = { status: 403, body: { detail: "Module désactivé.", code: "module_disabled" } };

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("demandes à l'assistant IA (7D, 7E, 7G, 7H)", () => {
  const cases = [
    {
      name: "facture en une phrase (7H)",
      run: () => createAiSalesDraftAction("c1", IDLE, form({ text: " 3 tables à 450 000 " })),
      path: `${base}/sales-drafts`,
      body: { text: "3 tables à 450 000" },
      asked: fr.aiSales.asked,
      unavailable: fr.aiSales.unavailable,
    },
    {
      name: "question chiffrée (7D)",
      run: () => askAiQuestionAction("c1", IDLE, form({ question: "Trésorerie ?" })),
      path: `${base}/questions`,
      body: { question: "Trésorerie ?" },
      asked: fr.aiQuestions.asked,
      unavailable: fr.aiQuestions.unavailable,
    },
    {
      name: "saisie en une phrase (7G)",
      run: () => createAiGuidedDraftAction("c1", IDLE, form({ text: "Loyer payé 6 000 000" })),
      path: `${base}/guided-drafts`,
      body: { text: "Loyer payé 6 000 000" },
      asked: fr.aiGuided.asked,
      unavailable: fr.aiGuided.unavailable,
    },
    {
      name: "revue commentée (7E)",
      run: () => requestReviewCommentaryAction("c1", IDLE, form({ fiscal_year_id: "fy", date_to: "2026-12-31" })),
      path: `${base}/review-commentaries`,
      body: { fiscal_year_id: "fy", date_from: null, date_to: "2026-12-31" },
      asked: fr.aiReview.requested,
      unavailable: fr.aiReview.unavailable,
    },
  ];

  it.each(cases)("$name : demande transmise", async ({ run, path, body, asked }) => {
    const sent = stubApi(() => ({ status: 202, body: {} }));
    expect(await run()).toEqual({ status: "success", message: asked });
    expect(sent).toEqual([{ method: "POST", path, body }]);
  });

  it.each(cases)("$name : moteur indisponible (503) annoncé sans fallback", async ({ run, unavailable }) => {
    stubApi(() => ({ status: 503, body: { detail: "indisponible", code: "ai_unavailable" } }));
    expect(await run()).toEqual({ status: "error", message: unavailable });
  });

  it.each(cases)("$name : refus de l'API rendu", async ({ run }) => {
    stubApi(() => REFUS);
    expect(await run()).toMatchObject({ status: "error", message: "Module désactivé." });
  });

  it("« Créer le brouillon » de facture : une seule route, refus rendu", async () => {
    const sent = stubApi(() => ({ status: 201, body: {} }));
    expect(await applyAiSalesDraftAction("c1", "d1", IDLE)).toEqual({ status: "success", message: fr.aiSales.created });
    expect(sent[0]).toEqual({ method: "POST", path: `${base}/sales-drafts/d1/apply`, body: undefined });
    stubApi(() => REFUS);
    expect(await applyAiSalesDraftAction("c1", "d1", IDLE)).toMatchObject({ status: "error" });
  });
});

describe("déclenchements automatiques (7F)", () => {
  it("cases décochées envoyées comme désactivées, révision attendue", async () => {
    const sent = stubApi();
    const values = form({ revision: "4", draft_from_attachment: "on", weekly_review: "on" });
    expect(await updateAiAutomationAction("c1", IDLE, values)).toEqual({ status: "success", message: fr.aiAutomation.saved });
    expect(sent[0]).toEqual({
      method: "PUT",
      path: `${base}/automation`,
      body: { draft_from_attachment: true, categorize_statements: false, weekly_review: true, reminder_drafts: false, expected_revision: 4 },
    });
  });

  it("révision absente : 0 (l'API refusera un conflit), refus rendu", async () => {
    const sent = stubApi(() => ({ status: 409, body: { detail: "Réglages modifiés entre-temps.", code: "stale" } }));
    expect(await updateAiAutomationAction("c1", IDLE, form({}))).toMatchObject({ status: "error", message: "Réglages modifiés entre-temps." });
    expect(sent[0]?.body).toMatchObject({ expected_revision: 0 });
  });
});
