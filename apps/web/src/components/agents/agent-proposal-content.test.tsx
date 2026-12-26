import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { fr } from "@/lib/i18n/fr";
import { AgentProposalContent } from "./agent-proposal-content";

const base = { companyId: "c1", currency: "GNF", locale: "fr" as const, view: fr.aiAgents.view };

describe("AgentProposalContent", () => {
  it("affiche la liste de recouvrement priorisée avec ses liens et signalements", () => {
    render(
      <AgentProposalContent
        {...base}
        kind="relances_a_faire"
        payload={{
          as_of: "2026-12-28",
          total_count: 2,
          total_outstanding: "9200000",
          truncated: false,
          by_bucket: { plus_de_90: 0, "61_90": 0, "31_60": 1, "1_30": 1 },
          items: [
            {
              rank: 1,
              document_id: "d1",
              number: 7,
              partner: "Client A",
              due_on: "2026-11-20",
              days_late: 38,
              outstanding_ttc: "9000000",
              currency: "GNF",
              reminders_sent: 0,
              next_level: 1,
              bucket: "31_60",
              reasons: [],
              flags: ["sans_email"],
            },
          ],
        }}
      />,
    );
    expect(screen.getByRole("link", { name: /Facture n° 7 · Client A/ })).toHaveAttribute(
      "href",
      "/dossiers/c1/ventes/d1",
    );
    expect(screen.getByText(/pas d'adresse email/)).toBeInTheDocument();
    expect(screen.getByText(/2 facture\(s\) échue\(s\), 9\s200\s000/)).toBeInTheDocument();
    expect(screen.queryByText("Contenu brut")).not.toBeInTheDocument();
  });

  it("affiche les paires du rapprochement et les lignes ambiguës", () => {
    render(
      <AgentProposalContent
        {...base}
        kind="rapprochements_releve"
        payload={{
          statement_id: "s1",
          truncated: false,
          unmatched: [],
          pairs: [
            {
              line_id: "l1", line_no: 1, value_date: "2026-12-02", amount: "250000", label: "VIR CLIENT A",
              movement_id: "m1", movement_date: "2026-12-02", movement_label: "Règlement A", entry_number: 12,
              score: 40, days_apart: 0, reasons: [],
            },
          ],
          ambiguous: [{ line_id: "l2", line_no: 2, value_date: "2026-12-03", amount: "-5000", label: "FRAIS", candidates: 2 }],
        }}
      />,
    );
    expect(screen.getByText(/Rapprochements proposés \(1\)/)).toBeInTheDocument();
    expect(screen.getByText(/Ligne 1 · 02\/12\/2026 · 250\s000/)).toBeInTheDocument();
    expect(screen.getByText(/2 candidats/)).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "Ouvrir" })[0]).toHaveAttribute("href", "/dossiers/c1/tresorerie");
  });

  it("affiche le rapport DAF avec variations libellées et constats", () => {
    render(
      <AgentProposalContent
        {...base}
        kind="rapport_daf"
        payload={{
          as_of: "2026-12-28",
          week: "2026-S53",
          treasury: { total: "-925000", accounts: [], source: "tresorerie" },
          activity: { revenue_ytd: "1475000", result_ytd: "-925000", drafts: 1, source: "" },
          margin_wcr: { available: false, reason: "aucun_exercice", source: "parametres" },
          receivables: { outstanding_ttc: "0", overdue_ttc: "0", dso_days: 0, source: "ventes" },
          payables: { outstanding_ttc: "0", overdue_ttc: "0", dpo_days: 0, source: "achats" },
          forecast: { available: false, reason: "module_inactif", source: "tresorerie/previsions" },
          variations: { since: "2026-12-21", items: { tresorerie: { previous: "-1425000", current: "-925000", delta: "500000" } } },
          anomalies: [{ code: "brouillons_non_valides", count: 1, source: "ecritures" }],
        }}
      />,
    );
    expect(screen.getByText(/Trésorerie : -1\s425\s000/)).toBeInTheDocument();
    expect(screen.getByText("Écritures en brouillon non validées")).toBeInTheDocument();
    expect(screen.getAllByText("Non disponible")).toHaveLength(2);
    expect(screen.queryByText("Contenu brut")).not.toBeInTheDocument();
  });

  it("affiche le contrôle qualité et signale une chaîne d'audit rompue", () => {
    render(
      <AgentProposalContent
        {...base}
        kind="controle_qualite"
        payload={{
          as_of: "2026-12-28",
          week: "2026-S53",
          period: null,
          review: [{ rule: "old_drafts", severity: "info", count: 1, entries: [], accounts: [], source: "revue" }],
          audit_chain: { ok: false, events_checked: 3, broken_at_seq: 4, reason: "contenu altéré", severity: "important", source: "journal-audit" },
          unmapped_accounts: { count: 0, accounts: [], source: "etats-financiers" },
          missing_data: [
            { code: "client_sans_email", count: 1, partners: [{ id: "p1", name: "Client B" }], source: "tiers" },
          ],
          reconciliation: { pending_lines: 0, oldest_value_date: null, source: "tresorerie" },
          summary: { important: 1, attention: 0, info: 1 },
        }}
      />,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("rompue à l'événement 4");
    expect(screen.getByText(/Vieux brouillons \(1\)/)).toBeInTheDocument();
    expect(screen.getByText("Client B")).toBeInTheDocument();
    expect(screen.getByText("Aucune ligne de relevé à rapprocher.")).toBeInTheDocument();
  });

  it("retombe sur le contenu brut si la forme est inattendue (montant non entier)", () => {
    render(
      <AgentProposalContent
        {...base}
        kind="relances_a_faire"
        payload={{ total_count: 1, total_outstanding: "12.5", by_bucket: {}, items: [] }}
      />,
    );
    expect(screen.getByText("Contenu brut")).toBeInTheDocument();
    expect(screen.getByText(/"12.5"/)).toBeInTheDocument();
  });

  it("affiche en brut une nature inconnue", () => {
    render(<AgentProposalContent {...base} kind="brouillon_ecriture" payload={{ a: 1 }} />);
    expect(screen.getByText("Contenu brut")).toBeInTheDocument();
  });

  it("refuse un lien source hors du dossier", () => {
    render(
      <AgentProposalContent
        {...base}
        kind="controle_qualite"
        payload={{
          review: [],
          audit_chain: { ok: true, events_checked: 1, source: "https://exemple.test" },
          unmapped_accounts: { count: 0, accounts: [], source: "etats-financiers" },
          missing_data: [],
          reconciliation: { pending_lines: 0, oldest_value_date: null, source: "tresorerie" },
          summary: { important: 0, attention: 0, info: 0 },
        }}
      />,
    );
    expect(screen.getByText("Contenu brut")).toBeInTheDocument();
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });
});
