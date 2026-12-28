import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { LicenseBanner } from "@/components/licenses/license-banner";

afterEach(() => {
  cleanup();
  window.sessionStorage.clear();
});

const props = {
  companyId: "c1",
  message: "Période d'essai : il reste 3 jour(s).",
  reassurance: "Vos données restent accessibles.",
  dismissLabel: "Masquer pour aujourd'hui",
};

describe("LicenseBanner", () => {
  it("affiche le message puis se masque pour la journée", () => {
    render(<LicenseBanner {...props} />);
    expect(screen.getByRole("note")).toHaveTextContent("il reste 3 jour(s)");
    fireEvent.click(screen.getByRole("button", { name: props.dismissLabel }));
    expect(screen.queryByRole("note")).toBeNull();
    cleanup();
    render(<LicenseBanner {...props} />);
    expect(screen.queryByRole("note")).toBeNull();
  });

  it("reste masqué seulement pour le dossier concerné", () => {
    render(<LicenseBanner {...props} />);
    fireEvent.click(screen.getByRole("button", { name: props.dismissLabel }));
    cleanup();
    render(<LicenseBanner {...props} companyId="c2" />);
    expect(screen.getByRole("note")).toBeInTheDocument();
  });
});
