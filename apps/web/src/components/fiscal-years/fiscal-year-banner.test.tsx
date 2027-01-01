import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { FiscalYearBanner } from "@/components/fiscal-years/fiscal-year-banner";
import type { ActionState } from "@/lib/actions/state";
import { fiscalYearBanner } from "@/lib/fiscal-year-banner";
import { en } from "@/lib/i18n/en";
import { fr } from "@/lib/i18n/fr";

const base = {
  today: "2026-12-10",
  level: "ending" as const,
  current_start: "2026-01-01",
  current_end: "2026-12-31",
  days_left: 21,
  next_exists: false,
  proposed_start: "2027-01-01",
  proposed_end: "2027-12-31",
  ending_soon_days: 45,
};
const t = fr.fiscalYearBanner;

describe("fiscalYearBanner", () => {
  it("fin proche : bandeau orange, jours restants et exercice civil suivant", () => {
    expect(fiscalYearBanner(base, t, "fr")).toEqual({
      tone: "warning",
      message:
        "L'exercice en cours se termine le 31/12/2026 (il reste 21 jour(s)) et l'exercice suivant n'est pas encore créé.",
      createLabel: "Créer l'exercice 2027",
    });
  });

  it("aucun exercice ne couvre aujourd'hui : bandeau rouge", () => {
    const uncovered = { ...base, today: "2027-01-01", level: "uncovered" as const, current_start: null, current_end: null, days_left: null };
    expect(fiscalYearBanner(uncovered, t, "fr")).toEqual({
      tone: "danger",
      message: "Aucun exercice ne couvre la date du jour : vous ne pouvez plus enregistrer de pièce datée d'aujourd'hui.",
      createLabel: "Créer l'exercice 2027",
    });
    expect(fiscalYearBanner(uncovered, en.fiscalYearBanner, "en")?.message).toBe(
      "No financial year covers today: you can no longer record any document dated today.",
    );
  });

  it("exercice décalé : libellé avec les dates", () => {
    const shifted = { ...base, proposed_start: "2027-07-01", proposed_end: "2028-06-30" };
    expect(fiscalYearBanner(shifted, t, "fr")?.createLabel).toBe("Créer l'exercice du 01/07/2027 au 30/06/2028");
    expect(fiscalYearBanner(shifted, en.fiscalYearBanner, "en")?.createLabel).toBe(
      "Create the financial year 01/07/2027 – 30/06/2028",
    );
  });

  it("rien à signaler : aucun bandeau", () => {
    expect(fiscalYearBanner({ ...base, level: "ok", next_exists: true }, t, "fr")).toBeNull();
  });
});

describe("FiscalYearBanner", () => {
  const content = fiscalYearBanner(base, t, "fr")!;
  const labels = { askManager: t.askManager, keepOpen: t.keepOpen, pendingLabel: fr.common.pending };

  it("gestionnaire : bouton de création de l'exercice proposé", () => {
    const action = vi.fn(async (_state: ActionState) => ({ status: "success" }) as ActionState);
    render(<FiscalYearBanner content={content} action={action} {...labels} />);
    expect(screen.getByRole("note")).toHaveTextContent("il reste 21 jour(s)");
    expect(screen.getByRole("button", { name: "Créer l'exercice 2027" })).toBeEnabled();
    expect(screen.getByText(t.keepOpen)).toBeInTheDocument();
    expect(screen.queryByText(t.askManager)).toBeNull();
  });

  it("sans droit de création : pas de bouton, à qui s'adresser", () => {
    const uncovered = fiscalYearBanner({ ...base, level: "uncovered", current_end: null, days_left: null }, t, "fr")!;
    render(<FiscalYearBanner content={uncovered} action={null} {...labels} />);
    expect(screen.getByRole("alert")).toHaveTextContent("vous ne pouvez plus enregistrer");
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.getByText("Demandez au dirigeant ou au comptable de créer l'exercice suivant.")).toBeInTheDocument();
  });
});
