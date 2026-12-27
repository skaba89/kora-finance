import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { fr } from "@/lib/i18n/fr";
import { PageNav } from "./page-nav";

const text = { pageRange: fr.common.pageRange, previous: fr.common.previous, next: fr.common.next };
const props = { label: "Pages des mouvements", size: 200, previousHref: "?page=prec", nextHref: "?page=suiv", text };

describe("navigation entre les pages de la trésorerie", () => {
  it("liste complète sur une page : rien d'affiché", () => {
    const { container } = render(<PageNav {...props} total={120} offset={0} count={120} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("première page d'une longue liste : bornes et lien Suivant seulement", () => {
    render(<PageNav {...props} total={450} offset={0} count={200} />);
    expect(screen.getByRole("navigation", { name: "Pages des mouvements" })).toHaveTextContent("1–200 sur 450");
    expect(screen.getByRole("link", { name: fr.common.next })).toHaveAttribute("href", "?page=suiv");
    expect(screen.queryByRole("link", { name: fr.common.previous })).toBeNull();
  });

  it("dernière page : lien Précédent seulement", () => {
    render(<PageNav {...props} total={450} offset={400} count={50} />);
    expect(screen.getByRole("navigation")).toHaveTextContent("401–450 sur 450");
    expect(screen.getByRole("link", { name: fr.common.previous })).toHaveAttribute("href", "?page=prec");
    expect(screen.queryByRole("link", { name: fr.common.next })).toBeNull();
  });

  it("page devenue vide après une suppression : retour possible, pas de Suivant", () => {
    render(<PageNav {...props} total={150} offset={200} count={0} />);
    expect(screen.getByRole("navigation")).toHaveTextContent("0–0 sur 150");
    expect(screen.getByRole("link", { name: fr.common.previous })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: fr.common.next })).toBeNull();
  });
});
