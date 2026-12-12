import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { SimulationBanner } from "./simulation-banner";

describe("bandeau de simulation de la paie (P17)", () => {
  it("annonce la simulation et la validation requise en français", () => {
    render(<SimulationBanner english={false} />);
    expect(screen.getByRole("note").textContent).toContain("SIMULATION — document non réglementaire");
    expect(screen.getByRole("note").textContent).toContain("expert-comptable guinéen");
  });

  it("existe en anglais et ne propose aucun moyen de le masquer", () => {
    render(<SimulationBanner english />);
    expect(screen.getByRole("note").textContent).toContain("SIMULATION — not a statutory document");
    expect(screen.queryByRole("button")).toBeNull();
  });
});
