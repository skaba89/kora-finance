import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { ActionState } from "@/lib/actions/state";
import { en } from "@/lib/i18n/en";
import { fr } from "@/lib/i18n/fr";

import { ReasonForm } from "./reason-form";
import { ScopeUsageCard } from "./scope-usage-card";
import { UsageTile } from "./usage-tile";

describe("tuile de consommation", () => {
  it("alerte seulement en cas de dépassement", () => {
    const { rerender } = render(
      <UsageTile label="Dossiers actifs" t={fr.usage} usage={{ used: 2, limit: 3, remaining: 1, exceeded: false }} />,
    );
    expect(screen.getByText("2 / 3")).toBeVisible();
    expect(screen.queryByText(fr.usage.exceeded)).toBeNull();
    expect(screen.queryByText(fr.usage.reached)).toBeNull();
    rerender(<UsageTile label="Dossiers actifs" t={fr.usage} usage={{ used: 3, limit: 3, remaining: 0, exceeded: false }} />);
    expect(screen.getByText(fr.usage.reached)).toBeVisible();
    rerender(<UsageTile label="Dossiers actifs" t={fr.usage} usage={{ used: 4, limit: 3, remaining: 0, exceeded: true }} />);
    expect(screen.getByText(fr.usage.exceeded)).toBeVisible();
  });
  it("affiche un plafond illimité", () => {
    render(<UsageTile label="Active companies" t={en.usage} usage={{ used: 7, limit: null, remaining: null, exceeded: false }} />);
    expect(screen.getByText("7 (unlimited)")).toBeVisible();
    expect(screen.getByText("No limit")).toBeVisible();
  });
});

describe("abonnement vu par le client", () => {
  const scope = { kind: "firm" as const, starts_on: "2026-01-01", ends_on: "2027-01-01", dossiers: null, collaborators: null };
  it("ne montre aucun chiffre à qui n'administre pas le titulaire", () => {
    render(<ScopeUsageCard scope={scope} mode="observe" t={fr.usage} locale="fr" />);
    expect(screen.getByText(fr.usage.hidden)).toBeVisible();
    expect(screen.queryByRole("group")).toBeNull();
  });
  it("explique le mode appliqué à l'administrateur du titulaire", () => {
    const usage = { used: 1, limit: 2, remaining: 1, exceeded: false };
    render(<ScopeUsageCard scope={{ ...scope, dossiers: usage, collaborators: usage }} mode="enforce" t={fr.usage} locale="fr" />);
    expect(screen.getByRole("group", { name: fr.usage.dossiers })).toBeVisible();
    expect(screen.getByText(fr.usage.enforce)).toBeVisible();
  });
});

describe("formulaire avec motif", () => {
  afterEach(() => vi.restoreAllMocks());
  const labels = { submit: "Archiver", confirm: "Archiver ?", reason: "Motif", reasonHint: "Obligatoire", pending: "…" };

  it("n'envoie qu'après confirmation, avec le motif", async () => {
    const action = vi.fn(async (_: ActionState, __: FormData): Promise<ActionState> => ({ status: "success" }));
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    render(<ReasonForm action={action} labels={labels} fieldId="test" />);
    const reason = screen.getByLabelText("Motif");
    expect(reason).toBeRequired();
    fireEvent.change(reason, { target: { value: "Cessation" } });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Archiver" })); });
    expect(action).not.toHaveBeenCalled();
    confirm.mockReturnValue(true);
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Archiver" })); });
    expect(action).toHaveBeenCalledOnce();
    expect(action.mock.calls[0]?.[1].get("reason")).toBe("Cessation");
  });
});
