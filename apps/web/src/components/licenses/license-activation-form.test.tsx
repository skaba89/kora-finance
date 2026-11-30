import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { LicenseActivationForm } from "@/components/licenses/license-activation-form";
import type { ActionState } from "@/lib/actions/state";

const labels = {
  activate: "Activer",
  reason: "Motif de l’activation",
  reasonHint: "Obligatoire, conservé dans le journal d’audit.",
  confirm: "Convertir cette période d’essai en période payante ? La conversion est définitive.",
  pending: "Envoi…",
};

function setup(result: ActionState = { status: "success", message: "Enregistré" }) {
  const action = vi.fn(async (_state: ActionState, _formData: FormData) => result);
  render(<LicenseActivationForm action={action} labels={labels} fieldId="test" />);
  return action;
}

describe("formulaire d’activation d’une période d’essai", () => {
  afterEach(() => vi.restoreAllMocks());

  it("exige un motif borné avant tout envoi", () => {
    setup();
    const reason = screen.getByLabelText(labels.reason);
    expect(reason).toBeRequired();
    expect(reason).toHaveAttribute("minLength", "3");
    expect(reason).toHaveAttribute("maxLength", "500");
    expect(reason).toHaveAccessibleDescription(labels.reasonHint);
  });

  it("propose l’activation avec confirmation explicite et transmet le motif", async () => {
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);
    const action = setup();
    fireEvent.change(screen.getByLabelText(labels.reason), {
      target: { value: "Paiement d’ouverture reçu" },
    });
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: labels.activate }));
    });
    expect(confirm).toHaveBeenCalledWith(labels.confirm);
    expect(action).toHaveBeenCalledOnce();
    const formData = action.mock.calls[0]?.[1];
    expect(formData?.get("reason")).toBe("Paiement d’ouverture reçu");
  });

  it("n’envoie rien si l’administrateur annule la confirmation", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(false);
    const action = setup();
    fireEvent.change(screen.getByLabelText(labels.reason), {
      target: { value: "Paiement d’ouverture reçu" },
    });
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: labels.activate }));
    });
    expect(action).not.toHaveBeenCalled();
  });

  it("affiche l’erreur renvoyée par l’API (période suspendue)", async () => {
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);
    setup({ status: "error", message: "Période suspendue : réactivez-la avant la conversion." });
    fireEvent.change(screen.getByLabelText(labels.reason), { target: { value: "Paiement reçu" } });
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: labels.activate }));
    });
    expect(confirm).toHaveBeenCalledWith(labels.confirm);
    expect(await screen.findByRole("alert")).toHaveTextContent("réactivez");
  });
});
