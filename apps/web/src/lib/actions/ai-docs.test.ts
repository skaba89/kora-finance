import { afterEach, describe, expect, it, vi } from "vitest";

import { fr } from "@/lib/i18n/fr";
import { form, IDLE, nextHeadersMock, stubApi } from "@/test/server-actions";

vi.mock("next/headers", () => nextHeadersMock());
vi.mock("next/cache", () => ({ refresh: vi.fn(), revalidatePath: vi.fn() }));

const actions = await import("./ai-docs");
const g = fr.aiDocs;

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("question sur les pièces (A09)", () => {
  it("envoie la question et annonce la recherche", async () => {
    const sent = stubApi(() => ({ status: 202, body: {} }));
    expect(await actions.askAiDocQuestionAction("c1", IDLE, form({ question: "Quel préavis ?" }))).toEqual({
      status: "success",
      message: g.asked,
    });
    expect(sent[0]?.path).toBe("/api/v1/companies/c1/ai/doc-questions");
    expect(sent[0]?.body).toEqual({ question: "Quel préavis ?" });
  });

  it("assistant indisponible ou refus du serveur", async () => {
    stubApi(() => ({ status: 503, body: { detail: "IA désactivée." } }));
    expect(await actions.askAiDocQuestionAction("c1", IDLE, form({ question: "x" }))).toEqual({
      status: "error",
      message: g.unavailable,
    });
    stubApi(() => ({ status: 403, body: { detail: "Module désactivé." } }));
    expect(await actions.askAiDocQuestionAction("c1", IDLE, form({ question: "x" }))).toEqual({
      status: "error",
      message: "Module désactivé.",
      errors: [],
    });
  });
});
