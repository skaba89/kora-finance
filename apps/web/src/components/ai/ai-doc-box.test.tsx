import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { components } from "@/lib/api/schema";
import { fr } from "@/lib/i18n/fr";

vi.mock("@/lib/actions/ai-docs", () => ({ askAiDocQuestionAction: vi.fn() }));
vi.mock("@/components/attachments/reading-auto-refresh", () => ({ ReadingAutoRefresh: () => null }));

const { AiDocBox } = await import("./ai-doc-box");

type Question = components["schemas"]["DocQuestionOut"];
const g = fr.aiDocs;

const question = (over: Partial<Question> = {}): Question => ({
  id: "q1",
  question: "Quel est le préavis du bail ?",
  status: "succeeded",
  error_code: null,
  model: "qwen3:8b",
  created_at: "2026-12-31T08:00:00+00:00",
  completed_at: "2026-12-31T08:01:00+00:00",
  result: {
    answer: "Le préavis est de trois mois.",
    citations: [
      {
        ref: "E1",
        attachment_id: "a1",
        entry_id: "e1",
        filename: "bail.pdf",
        excerpt: "Article 7 - Préavis : trois mois par lettre recommandée.",
      },
    ],
    checks: [],
  },
  ...over,
});

const show = (questions: Question[], engine: "dsig" | "disabled" = "dsig") =>
  render(<AiDocBox companyId="c1" engine={engine} questions={questions} t={fr} />);

describe("AiDocBox", () => {
  it("moteur désactivé : message, sans formulaire", () => {
    show([], "disabled");
    expect(screen.getByText(g.engineOff)).toBeInTheDocument();
    expect(screen.queryByLabelText(g.label)).not.toBeInTheDocument();
  });

  it("affiche la réponse et ses sources cliquables", () => {
    show([question()]);
    expect(screen.getByLabelText(g.label)).toBeInTheDocument();
    expect(screen.getByText("Le préavis est de trois mois.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "bail.pdf" })).toHaveAttribute("href", "/dossiers/c1/pieces/a1");
    expect(screen.getByRole("link", { name: g.openEntry })).toHaveAttribute("href", "/dossiers/c1/ecritures/e1");
    expect(screen.getByText(/lettre recommandée/)).toBeInTheDocument();
  });

  it("rien trouvé, en cours, interrompu, échec", () => {
    show([
      question({ id: "q2", result: { answer: null, citations: [], checks: ["rien_trouve"] } }),
      question({ id: "q3", status: "pending", result: null, completed_at: null }),
      question({ id: "q4", status: "expired", result: null }),
      question({ id: "q5", status: "failed", result: null, error_code: "timeout" }),
    ]);
    expect(screen.getByText(g.checks.rien_trouve!)).toBeInTheDocument();
    expect(screen.getByText(g.pending)).toBeInTheDocument();
    expect(screen.getByText(g.expired)).toBeInTheDocument();
    expect(screen.getByText("Pas de réponse (timeout).")).toBeInTheDocument();
  });

  it("aucune question", () => {
    show([]);
    expect(screen.getByText(g.none)).toBeInTheDocument();
  });
});
