import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { LANDING } from "@/lib/landing";

import { LandingPage } from "./landing-page";

describe("LandingPage", () => {
  it("un seul titre principal et des liens vers l'inscription et la connexion", () => {
    render(<LandingPage content={LANDING.fr} />);
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Pilotez vos finances");
    const signup = screen.getAllByRole("link", { name: /Créer un compte/ });
    expect(signup.every((link) => link.getAttribute("href") === "/inscription")).toBe(true);
    expect(screen.getAllByRole("link", { name: "Connexion" })[0]).toHaveAttribute("href", "/connexion");
  });

  it("distingue visiblement les modules disponibles et en préparation", () => {
    const { container } = render(<LandingPage content={LANDING.fr} />);
    const planned = container.querySelector('[data-module="paie"]') as HTMLElement;
    expect(planned).toHaveAttribute("data-status", "planned");
    expect(within(planned).getByText("En préparation")).toBeInTheDocument();
    const available = container.querySelector('[data-module="comptabilite"]') as HTMLElement;
    expect(within(available).getByText("Disponible")).toBeInTheDocument();
  });

  it("annonce l'illustration comme données fictives et les offres sur devis", () => {
    render(<LandingPage content={LANDING.en} />);
    expect(screen.getByRole("img", { name: /Illustration of the Kora Finance dashboard/ })).toBeInTheDocument();
    expect(screen.getByText("Illustration — sample data")).toBeInTheDocument();
    expect(screen.getAllByText("On quote")).toHaveLength(4);
    expect(screen.getAllByRole("link", { name: "Contact us" }).every((link) => link.getAttribute("href") === "#demo")).toBe(true);
  });

  it("chaque ancre de navigation pointe vers une section existante", () => {
    const { container } = render(<LandingPage content={LANDING.fr} />);
    const anchors = [...container.querySelectorAll('a[href^="#"]')].map((a) => a.getAttribute("href"));
    for (const href of new Set(anchors)) {
      expect(container.querySelector(href as string)).not.toBeNull();
    }
  });
});

describe("LandingPage — demande de démonstration (L15b)", () => {
  it("les appels à l'action mènent à la section #demo, qui accueille le formulaire", () => {
    const { container } = render(<LandingPage content={LANDING.fr} demoForm={<form aria-label="Formulaire de démonstration" />} />);
    const demoLinks = screen.getAllByRole("link", { name: /Demander une démonstration/ });
    expect(demoLinks.length).toBeGreaterThanOrEqual(2);
    expect(demoLinks.every((link) => link.getAttribute("href") === "#demo")).toBe(true);
    const section = container.querySelector("#demo") as HTMLElement;
    expect(within(section).getByRole("form", { name: "Formulaire de démonstration" })).toBeInTheDocument();
  });
});
