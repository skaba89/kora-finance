import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { CompanyNavigation } from "./company-navigation";

const pathnameMock = vi.fn();
vi.mock("next/navigation", () => ({ usePathname: () => pathnameMock() }));

const labels = {
  mainMenu: "Menu principal",
  searchModules: "Rechercher un module",
  noModules: "Aucun module",
  expandSidebar: "Déplier",
  collapseSidebar: "Replier",
  openMenu: "Ouvrir le menu",
  closeMenu: "Fermer le menu",
};
const base = "/dossiers/abc";
const groups = [
  { label: "", items: [{ href: base, label: "Tableau de bord", icon: "dashboard", exact: true }] },
  {
    label: "Gestion",
    items: [
      { href: `${base}/ventes`, label: "Ventes", icon: "sales" },
      { href: `${base}/achats`, label: "Achats", icon: "purchases" },
    ],
  },
  { label: "Comptabilité", items: [{ href: `${base}/balance`, label: "Balance", icon: "inconnue" }] },
];

function renderNavigation() {
  return render(<CompanyNavigation groups={groups} labels={labels} header={<span>Kankan Négoce</span>} />);
}

beforeEach(() => {
  pathnameMock.mockReturnValue(base);
  window.history.replaceState({}, "", base);
});

describe("navigation du dossier", () => {
  it("tous les liens autorisés, groupes dépliés, en-tête affiché", () => {
    renderNavigation();
    expect(screen.getByText("Kankan Négoce")).toBeInTheDocument();
    for (const name of ["Tableau de bord", "Ventes", "Achats", "Balance"]) {
      expect(screen.getByRole("link", { name })).toBeInTheDocument();
    }
    expect(screen.getByRole("button", { name: "Gestion" })).toHaveAttribute("aria-expanded", "true");
  });

  it("recherche sans accents, message si rien ne correspond, Échap efface", () => {
    renderNavigation();
    const search = screen.getByRole("searchbox", { name: "Rechercher un module" });
    fireEvent.change(search, { target: { value: "comptabilite" } });
    expect(screen.getByRole("link", { name: "Balance" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Ventes" })).not.toBeInTheDocument();
    fireEvent.change(search, { target: { value: "paie" } });
    expect(screen.getByRole("status")).toHaveTextContent("Aucun module");
    fireEvent.keyDown(search, { key: "Escape" });
    expect(search).toHaveValue("");
    expect(screen.getByRole("link", { name: "Ventes" })).toBeInTheDocument();
  });

  it("un groupe se replie, sauf celui de la page courante", () => {
    pathnameMock.mockReturnValue(`${base}/ventes/f1`);
    window.history.replaceState({}, "", `${base}/ventes/f1`);
    renderNavigation();
    expect(screen.getByRole("button", { name: "Gestion" })).toBeDisabled();
    const accounting = screen.getByRole("button", { name: "Comptabilité" });
    fireEvent.click(accounting);
    expect(accounting).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(accounting);
    expect(accounting).toHaveAttribute("aria-expanded", "true");
  });

  it("barre latérale repliable et menu mobile ouvert puis fermé par Échap", () => {
    const { container } = renderNavigation();
    const nav = container.querySelector("nav") as HTMLElement;
    fireEvent.click(screen.getByRole("button", { name: "Replier" }));
    expect(nav).toHaveAttribute("data-compact", "true");
    expect(screen.getByRole("button", { name: "Déplier" })).toHaveAttribute("aria-pressed", "true");
    const toggle = screen.getByRole("button", { name: "Ouvrir le menu" });
    fireEvent.click(toggle);
    expect(nav).toHaveAttribute("data-mobile-open", "true");
    vi.spyOn(toggle, "getClientRects").mockReturnValue([{}] as unknown as DOMRectList);
    fireEvent.keyDown(nav, { key: "Escape" });
    expect(nav).toHaveAttribute("data-mobile-open", "false");
  });

  it("Ctrl+K ouvre le menu et place le curseur dans la recherche", () => {
    const { container } = renderNavigation();
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    expect(container.querySelector("nav")).toHaveAttribute("data-mobile-open", "true");
    expect(screen.getByRole("searchbox", { name: "Rechercher un module" })).toHaveFocus();
  });
});
