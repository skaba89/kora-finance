import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { NavLink } from "./nav-link";

// Le chemin réel du navigateur est lu après hydratation (window.location) :
// le test simule le routage Next en déplaçant l'URL du document jsdom.
const pathnameMock = vi.fn();

vi.mock("next/navigation", () => ({ usePathname: () => pathnameMock() }));

describe("NavLink (surlignage de la page courante)", () => {
  beforeEach(() => {
    pathnameMock.mockReturnValue("/dossiers/abc");
    window.history.replaceState({}, "", "/dossiers/abc");
  });

  it("marque la page courante (aria-current=page) avec le style actif", () => {
    render(<NavLink href="/dossiers/abc">Balance</NavLink>);
    expect(screen.getByRole("link", { name: "Balance" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Balance" })).toHaveClass("font-semibold");
  });

  it("marque aussi les sous-sections (préfixe) sans toucher les autres rubriques", () => {
    pathnameMock.mockReturnValue("/dossiers/abc/balance");
    window.history.replaceState({}, "", "/dossiers/abc/balance");
    render(
      <>
        <NavLink href="/dossiers/abc">Dossier</NavLink>
        <NavLink href="/ventes">Ventes</NavLink>
      </>,
    );
    expect(screen.getByRole("link", { name: "Dossier" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Ventes" })).not.toHaveAttribute("aria-current");
    expect(screen.getByRole("link", { name: "Ventes" })).toHaveClass("text-muted-foreground");
  });

  it("exact=true exige l'égalité stricte du chemin (pas de surlignage des enfants)", () => {
    pathnameMock.mockReturnValue("/dossiers/abc/balance");
    window.history.replaceState({}, "", "/dossiers/abc/balance");
    render(
      <NavLink href="/dossiers/abc" exact>
        Dossier
      </NavLink>,
    );
    expect(screen.getByRole("link", { name: "Dossier" })).not.toHaveAttribute("aria-current");
  });

  it("aucune page courante avant hydratation (rendu serveur) : rien n'est surligné", () => {
    pathnameMock.mockReturnValue(undefined);
    render(<NavLink href="/dossiers/abc">Dossier</NavLink>);
    expect(screen.getByRole("link", { name: "Dossier" })).not.toHaveAttribute("aria-current");
  });
});
