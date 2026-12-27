import { describe, expect, it } from "vitest";

import { engineOfModel } from "@/lib/ai-engine";
import { en } from "@/lib/i18n/en";
import { fr } from "@/lib/i18n/fr";
import { interpolate } from "@/lib/i18n/interpolate";

describe("moteur IA annoncé", () => {
  it("déduit le moteur d'une réponse du modèle enregistré", () => {
    expect(engineOfModel("claude-opus-5-5")).toBe("claude");
    expect(engineOfModel("qwen3:8b")).toBe("dsig");
    expect(engineOfModel(null)).toBeNull();
    expect(engineOfModel("")).toBeNull();
  });

  it("aucun texte d'information ne nomme Claude en dur : le moteur est inséré", () => {
    for (const t of [fr, en]) {
      const notices = [t.treasury.ai.notice, t.treasury.ai.confirmRequest, t.aiQuestions.notice, t.aiReview.notice];
      for (const notice of notices) {
        expect(notice).toContain("{engine}");
        expect(notice).not.toMatch(/Claude|Anthropic/);
      }
      expect(interpolate(t.aiQuestions.notice, { engine: t.aiEngine.dsig })).not.toContain("{engine}");
    }
    expect(interpolate(fr.aiReview.notice, { engine: fr.aiEngine.claude })).toContain("(Claude, Anthropic)");
    expect(interpolate(fr.aiReview.notice, { engine: fr.aiEngine.dsig })).toContain(
      "(modèle local de la passerelle DSIG)",
    );
  });
});
