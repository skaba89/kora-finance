import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ErrorScreen } from "./error-screen";

// Le dictionnaire est résolu depuis le segment [lang] de la route.
vi.mock("next/navigation", () => ({ useParams: () => ({ lang: "fr" }) }));

describe("ErrorScreen (boundaries d'erreur applicative)", () => {
  afterEach(() => vi.restoreAllMocks());

  it("message accessible ; le message technique reste confiné au bloc repliable", () => {
    const consoleSpy = vi.spyOn(console, "error").mockImplementation(() => {});
    render(<ErrorScreen error={new Error("boom")} reset={() => {}} />);
    expect(screen.getByRole("alert")).toHaveTextContent("Une erreur est survenue");
    expect(screen.getByText(/vos données déjà enregistrées sont intactes/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Réessayer" })).toBeInTheDocument();
    // Le message brut n'apparaît que dans le bloc repliable support, sans digest.
    const details = document.querySelector("details");
    expect(details?.textContent).toContain("boom");
    expect(details?.textContent).not.toContain("digest:");
    expect(screen.getByRole("alert").textContent).not.toContain("boom");
    expect(consoleSpy).toHaveBeenCalledTimes(1);
  });

  it("digest et message réservés au bloc repliable support ; navigation de secours", () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    const error = Object.assign(new Error("échec interne"), { digest: "abc123" });
    render(<ErrorScreen error={error} reset={() => {}} backHref="/dossiers/abc" />);
    expect(screen.getByText("Détails techniques (pour le support)")).toBeInTheDocument();
    expect(screen.getByText(/digest: abc123/)).toBeInTheDocument();
    expect(screen.getByText(/échec interne/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Retour au tableau de bord du dossier" })).toHaveAttribute(
      "href",
      "/dossiers/abc",
    );
  });

  it("un échec sans digest ni message n'affiche aucun bloc technique", () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    render(<ErrorScreen error={new Error()} reset={() => {}} />);
    expect(document.querySelector("details")).toBeNull();
    expect(screen.getByRole("button", { name: "Réessayer" })).toBeInTheDocument();
  });
});
