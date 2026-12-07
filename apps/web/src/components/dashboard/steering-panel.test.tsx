import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { SteeringPanel } from "./steering-panel";

describe("SteeringPanel", () => {
  it("ne rend rien sans indicateur disponible", () => {
    const { container } = render(<SteeringPanel items={[]} english={false} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("chaque indicateur est un lien vers son écran, avec sa tonalité", () => {
    render(
      <SteeringPanel
        english={false}
        items={[{ id: "budgets", tone: "danger", value: "1 / 3", message: "1 budget(s) dépassé(s).", href: "/dossiers/x/budgets" }]}
      />,
    );
    const link = screen.getByRole("link", { name: /Budgets conformes/ });
    expect(link).toHaveAttribute("href", "/dossiers/x/budgets");
    expect(link).toHaveTextContent("1 / 3");
    expect(link.closest("li")).toHaveAttribute("data-tone", "danger");
  });
});
