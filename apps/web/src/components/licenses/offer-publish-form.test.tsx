import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { LicenseCreateForm } from "@/components/licenses/license-create-form";
import { OfferPublishForm } from "@/components/licenses/offer-publish-form";
import type { ActionState } from "@/lib/actions/state";

const publishLabels = {
  submit: "Publier l’offre",
  code: "Code de l’offre",
  codeHint: "Minuscules, chiffres et tirets.",
  version: "Version",
  modules: "Modules inclus",
  modulesHint: "Cochez aussi les prérequis.",
  activeDossiers: "Plafond de dossiers actifs",
  collaborators: "Plafond de collaborateurs",
  limitHint: "Vide = illimité.",
  confirm: "Publier cette version ? Elle ne pourra plus être modifiée.",
  pending: "Envoi…",
};

const createLabels = {
  submit: "Attribuer",
  offer: "Version d’offre",
  noOffer: "Aucune offre publiée : publiez d’abord une version d’offre.",
  kind: "Type",
  kinds: { paid: "Payante", trial: "Essai" },
  startsOn: "Début (UTC)",
  endsOn: "Fin (exclusive)",
  endsOnHint: "Le dernier jour couvert est la veille.",
  reason: "Motif de l’attribution",
  reasonHint: "Obligatoire, conservé dans le journal d’audit.",
  confirm: "Ouvrir cette période ? Aucun module n’est activé.",
  pending: "Envoi…",
};

afterEach(() => vi.restoreAllMocks());

describe("formulaire de publication d’une offre", () => {
  function setup() {
    const action = vi.fn(async (_state: ActionState, _formData: FormData) => ({ status: "success" as const, message: "OK" }));
    render(
      <OfferPublishForm
        action={action}
        modules={[{ value: "accounting", label: "Comptabilité" }, { value: "ai", label: "Intelligence artificielle" }]}
        labels={publishLabels}
      />,
    );
    return action;
  }

  it("borne le code et la version, plafonds facultatifs", () => {
    setup();
    const code = screen.getByLabelText(publishLabels.code);
    expect(code).toBeRequired();
    expect(code).toHaveAttribute("maxLength", "64");
    expect(code).toHaveAttribute("pattern", "[a-z0-9][a-z0-9\\-]*");
    expect(screen.getByLabelText(publishLabels.version)).toHaveValue(1);
    expect(screen.getByLabelText(publishLabels.activeDossiers)).not.toBeRequired();
    expect(screen.getByLabelText(publishLabels.collaborators)).toHaveAttribute("min", "0");
    expect(screen.getByRole("group", { name: publishLabels.modules })).toHaveAccessibleDescription(publishLabels.modulesHint);
  });

  it("envoie les modules cochés après confirmation, rien si elle est annulée", async () => {
    const confirm = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValue(true);
    const action = setup();
    fireEvent.change(screen.getByLabelText(publishLabels.code), { target: { value: "pme-pro" } });
    fireEvent.click(screen.getByLabelText("Comptabilité"));
    fireEvent.click(screen.getByLabelText("Intelligence artificielle"));
    fireEvent.change(screen.getByLabelText(publishLabels.activeDossiers), { target: { value: "10" } });
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: publishLabels.submit }));
    });
    expect(action).not.toHaveBeenCalled();
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: publishLabels.submit }));
    });
    expect(confirm).toHaveBeenCalledWith(publishLabels.confirm);
    const formData = action.mock.calls[0]?.[1];
    expect(formData?.get("code")).toBe("pme-pro");
    expect(formData?.get("version")).toBe("1");
    expect(formData?.getAll("modules")).toEqual(["accounting", "ai"]);
    expect(formData?.get("active_dossiers")).toBe("10");
    expect(formData?.get("collaborators")).toBe("");
  });
});

describe("formulaire de première attribution", () => {
  const offers = [{ value: "1:pme-pro", label: "pme-pro v1" }, { value: "2:pme-pro", label: "pme-pro v2" }];

  it("sans offre publiée : explique, sans formulaire", () => {
    render(<LicenseCreateForm action={vi.fn()} offers={[]} today="2027-01-01" labels={createLabels} />);
    expect(screen.getByText(createLabels.noOffer)).toBeInTheDocument();
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("essai par défaut, début au plus tôt aujourd’hui, fin au lendemain, motif borné", () => {
    render(<LicenseCreateForm action={vi.fn()} offers={offers} today="2027-12-31" labels={createLabels} />);
    expect(screen.getByLabelText(createLabels.kind)).toHaveValue("trial");
    const startsOn = screen.getByLabelText(createLabels.startsOn);
    expect(startsOn).toHaveValue("2027-12-31");
    expect(startsOn).toHaveAttribute("min", "2027-12-31");
    expect(screen.getByLabelText(createLabels.endsOn)).toHaveAttribute("min", "2028-01-01");
    const reason = screen.getByLabelText(createLabels.reason);
    expect(reason).toHaveAttribute("minLength", "3");
    expect(reason).toHaveAttribute("maxLength", "500");
  });

  it("envoie offre, type, dates et motif après confirmation ; affiche le refus", async () => {
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);
    const action = vi.fn(async (_state: ActionState, _formData: FormData) => ({
      status: "error" as const, message: "Une période commerciale chevauche déjà ces dates.",
    }));
    render(<LicenseCreateForm action={action} offers={offers} today="2027-01-01" labels={createLabels} />);
    fireEvent.change(screen.getByLabelText(createLabels.offer), { target: { value: "2:pme-pro" } });
    fireEvent.change(screen.getByLabelText(createLabels.kind), { target: { value: "paid" } });
    fireEvent.change(screen.getByLabelText(createLabels.endsOn), { target: { value: "2028-01-01" } });
    fireEvent.change(screen.getByLabelText(createLabels.reason), { target: { value: "Contrat signé" } });
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: createLabels.submit }));
    });
    expect(confirm).toHaveBeenCalledWith(createLabels.confirm);
    const formData = action.mock.calls[0]?.[1];
    expect(formData?.get("offer")).toBe("2:pme-pro");
    expect(formData?.get("kind")).toBe("paid");
    expect(formData?.get("starts_on")).toBe("2027-01-01");
    expect(formData?.get("ends_on")).toBe("2028-01-01");
    expect(formData?.get("reason")).toBe("Contrat signé");
    expect(await screen.findByRole("alert")).toHaveTextContent("chevauche");
  });
});
