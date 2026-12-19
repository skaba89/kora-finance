import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { IntegritySection } from "./integrity-section";
import type { components } from "@/lib/api/schema";
import { fr } from "@/lib/i18n/fr";

type Check = components["schemas"]["IntegrityCheckOut"];

const NAMES: Check["check"][] = ["balanced_entries", "line_amounts", "entry_dates", "numbering", "trial_balance", "lettering"];

function result(overrides: Partial<Record<Check["check"], Partial<Check>>> = {}) {
  const checks = NAMES.map((name) => ({
    check: name,
    ok: true,
    count: 0,
    limit: 20,
    sources: ["journal_entries"],
    samples: [],
    ...overrides[name],
  }));
  return { fiscal_year_id: "fy", generated_at: "2026-12-18T17:00:00Z", ok: checks.every((c) => c.ok), checks };
}

describe("IntegritySection (P2-08)", () => {
  it("annonce que tous les contrôles sont réussis", () => {
    render(<IntegritySection result={result()} companyId="c1" labels={fr.integrity} />);
    expect(screen.getByRole("status")).toHaveTextContent("Les 6 contrôles d'intégrité sont réussis.");
    expect(screen.getAllByText("Réussi")).toHaveLength(6);
  });

  it("détaille une anomalie, relie l'écriture et signale les éléments non affichés", () => {
    const data = result({
      balanced_entries: {
        ok: false,
        count: 25,
        samples: [{ id: "e1", detail: "débit 1180000, crédit 1080000" }],
      },
      numbering: { ok: false, count: 1, samples: [{ id: "j1", detail: "journal VT : compteur 3 < numéro 7" }] },
    });
    render(<IntegritySection result={data} companyId="c1" labels={fr.integrity} />);
    expect(screen.getByRole("status")).toHaveTextContent("2 contrôle(s) d'intégrité en anomalie.");
    const entries = screen.getByRole("list", { name: "Écritures équilibrées" });
    expect(within(entries).getByRole("link", { name: "débit 1180000, crédit 1080000" })).toHaveAttribute(
      "href",
      "/dossiers/c1/ecritures/e1",
    );
    expect(screen.getByText("25 anomalie(s)")).toBeInTheDocument();
    expect(screen.getByText("1 premiers éléments affichés.")).toBeInTheDocument();
    // Un journal n'est pas une écriture : pas de lien.
    const journals = screen.getByRole("list", { name: "Numérotation des journaux" });
    expect(within(journals).queryByRole("link")).toBeNull();
  });
});
