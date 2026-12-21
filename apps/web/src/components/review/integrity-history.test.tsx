import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { IntegrityHistory } from "./integrity-history";
import { fr } from "@/lib/i18n/fr";

const base = {
  fiscal_year_id: "fy",
  run_date: "2026-12-14",
  requested_by_user_id: null,
  checks: [],
};

describe("IntegrityHistory (P2-08b)", () => {
  it("indique l'absence d'historique", () => {
    render(<IntegrityHistory runs={[]} labels={fr.integrity} locale="fr" />);
    expect(screen.getByText("Aucun contrôle conservé pour cet exercice.")).toBeInTheDocument();
  });

  it("liste les passages avec leur origine et leur résultat", () => {
    const runs = [
      { ...base, id: "r2", origin: "manual", ok: false, anomaly_count: 3, created_at: "2026-12-19T09:00:00Z", requested_by_user_id: "u1" },
      { ...base, id: "r1", origin: "scheduled", ok: true, anomaly_count: 0, created_at: "2026-12-14T06:00:00Z" },
    ];
    render(<IntegrityHistory runs={runs} labels={fr.integrity} locale="fr" />);
    const items = within(screen.getByRole("list", { name: "Historique des contrôles d'intégrité" })).getAllByRole("listitem");
    expect(items).toHaveLength(2);
    expect(items[0]).toHaveTextContent("Manuel");
    expect(items[0]).toHaveTextContent("3 anomalie(s)");
    expect(items[1]).toHaveTextContent("Planifié (lundi)");
    expect(items[1]).toHaveTextContent("Réussi");
  });
});
