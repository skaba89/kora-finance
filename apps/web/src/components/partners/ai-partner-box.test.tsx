import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { components } from "@/lib/api/schema";
import { fr } from "@/lib/i18n/fr";

vi.mock("@/lib/actions/ai-partners", () => ({ createAiPartnerDraftAction: vi.fn() }));
vi.mock("@/components/attachments/reading-auto-refresh", () => ({ ReadingAutoRefresh: () => null }));

const { AiPartnerBox } = await import("./ai-partner-box");

type Draft = components["schemas"]["PartnerDraftOut"];
const g = fr.aiPartners;

const draft = (over: Partial<Draft> = {}): Draft => ({
  id: "d1",
  text: "Mamadou Bah — Société Guinéenne de Négoce SARL — Tél. 622 12 34 56",
  status: "succeeded",
  error_code: null,
  model: "qwen3:8b",
  created_at: "2026-12-30T08:00:00+00:00",
  completed_at: "2026-12-30T08:01:00+00:00",
  result: {
    name: "Société Guinéenne de Négoce SARL",
    is_client: false,
    is_supplier: true,
    contact_name: "Mamadou Bah",
    phone: "622 12 34 56",
    email: null,
    address: null,
    tax_id: null,
    rccm: null,
    understood_as: "Fournisseur de ciment.",
    checks: ["doublon_possible"],
    duplicates: [{ id: "p1", name: "SGN Kaloum" }],
  },
  ...over,
});

const show = (drafts: Draft[], moduleOn = true, engine: "dsig" | "disabled" = "dsig") =>
  render(<AiPartnerBox companyId="c1" moduleOn={moduleOn} engine={engine} drafts={drafts} t={fr} />);

describe("AiPartnerBox", () => {
  it("module ou moteur désactivé : message, sans formulaire", () => {
    show([], false);
    expect(screen.getByText(g.moduleOff)).toBeInTheDocument();
    expect(screen.queryByLabelText(g.label)).not.toBeInTheDocument();
    show([], true, "disabled");
    expect(screen.getByText(g.engineOff)).toBeInTheDocument();
  });

  it("affiche la fiche contrôlée, les doublons et le lien vers le formulaire pré-rempli", () => {
    show([draft()]);
    expect(screen.getByLabelText(g.label)).toBeInTheDocument();
    expect(screen.getByText(/Société Guinéenne de Négoce SARL ·/)).toBeInTheDocument();
    expect(screen.getByText("Contact : Mamadou Bah")).toBeInTheDocument();
    expect(screen.getByText("Téléphone : 622 12 34 56")).toBeInTheDocument();
    expect(screen.getByText(g.checks.doublon_possible!)).toBeInTheDocument();
    expect(screen.getByText(/SGN Kaloum/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: g.open })).toHaveAttribute(
      "href",
      "/dossiers/c1/tiers?proposition=d1#fiche-tiers",
    );
  });

  it("nom et type à compléter, demande en cours, perdue ou en échec", () => {
    const empty = draft().result!;
    show([
      draft({ id: "a", result: { ...empty, name: null, is_supplier: false, checks: [], duplicates: [] } }),
      draft({ id: "b", status: "pending", result: null }),
      draft({ id: "c", status: "expired", result: null }),
      draft({ id: "d", status: "failed", error_code: "out_of_scope", result: null }),
      draft({ id: "e", status: "failed", error_code: "busy", result: null }),
    ]);
    expect(screen.getByText(g.nameToFill)).toBeInTheDocument();
    expect(screen.getByText(new RegExp(g.kindToChoose))).toBeInTheDocument();
    expect(screen.getByText(g.pending)).toBeInTheDocument();
    expect(screen.getByText(g.expired)).toBeInTheDocument();
    expect(screen.getByText(g.errors.out_of_scope!)).toBeInTheDocument();
    expect(screen.getByText("Pas de résultat (busy).")).toBeInTheDocument();
  });

  it("aucun texte analysé", () => {
    show([]);
    expect(screen.getByText(g.none)).toBeInTheDocument();
  });
});
