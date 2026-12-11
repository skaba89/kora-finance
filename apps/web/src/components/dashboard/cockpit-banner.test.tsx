import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { CockpitBanner } from "./cockpit-banner";

describe("CockpitBanner", () => {
  it("expose le profil pour la recette et masque le profil vide", () => {
    const { rerender } = render(<CockpitBanner profile="lecteur" english={false} />);
    expect(screen.getByRole("status")).toHaveAttribute("data-cockpit-profile", "lecteur");
    expect(screen.getByText("Cockpit lecture seule")).toBeInTheDocument();
    rerender(<CockpitBanner profile="vide" english />);
    expect(screen.queryByRole("status")).toBeNull();
  });
});
