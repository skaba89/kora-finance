import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { SkipLink } from "./skip-link";

describe("SkipLink (a11y — premier arrêt clavier)", () => {
  it("cible la zone principale et est masqué visuellement tant qu'il n'a pas le focus", () => {
    render(<SkipLink label="Aller au contenu principal" />);
    const link = screen.getByRole("link", { name: "Aller au contenu principal" });
    expect(link).toHaveAttribute("href", "#main-content");
    expect(link).toHaveClass("sr-only");
  });

  it("devient visible et focalisable au clavier (focus:not-sr-only)", () => {
    render(<SkipLink label="Aller au contenu principal" />);
    const link = screen.getByRole("link", { name: "Aller au contenu principal" });
    link.focus();
    expect(document.activeElement).toBe(link);
    expect(link).toHaveClass("focus:not-sr-only", "focus:fixed", "focus:z-50");
  });
});
