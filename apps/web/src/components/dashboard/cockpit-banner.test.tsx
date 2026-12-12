import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { CockpitBanner } from "./cockpit-banner";

describe("CockpitBanner", () => {
  it("expose une région nommée pour la recette et masque le profil vide", () => {
    const { rerender } = render(<CockpitBanner profile="lecteur" english={false} />);
    const region = screen.getByRole("region", { name: "Cockpit lecture seule" });
    expect(region).toHaveAttribute("data-cockpit-profile", "lecteur");
    expect(region).toHaveAttribute("aria-labelledby", "cockpit-profil-lecteur");
    rerender(<CockpitBanner profile="vide" english />);
    expect(screen.queryByRole("region", { name: "Cockpit lecture seule" })).toBeNull();
  });
});
