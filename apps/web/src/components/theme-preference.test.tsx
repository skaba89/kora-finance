import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ThemePreference, ThemeSelector } from "./theme-preference";

const labels = { label: "Thème", system: "Système", light: "Clair", dark: "Sombre" };
let systemDark = false;
const listeners = new Set<() => void>();

beforeEach(() => {
  window.localStorage.clear();
  document.documentElement.classList.remove("dark");
  systemDark = false;
  vi.stubGlobal("matchMedia", (query: string) => ({
    get matches() {
      return query.includes("dark") && systemDark;
    },
    addEventListener: (_: string, callback: () => void) => listeners.add(callback),
    removeEventListener: (_: string, callback: () => void) => listeners.delete(callback),
  }));
});

afterEach(() => {
  vi.unstubAllGlobals();
  listeners.clear();
});

describe("préférence de thème", () => {
  it("système clair par défaut : pas de classe sombre", () => {
    render(<ThemePreference />);
    expect(document.documentElement).not.toHaveClass("dark");
  });

  it("suit le système quand il passe en sombre", () => {
    render(<ThemePreference />);
    act(() => {
      systemDark = true;
      listeners.forEach((callback) => callback());
    });
    expect(document.documentElement).toHaveClass("dark");
  });

  it("choix « Sombre » enregistré et appliqué, puis « Clair » l'emporte sur un système sombre", () => {
    systemDark = true;
    render(
      <>
        <ThemePreference />
        <ThemeSelector labels={labels} />
      </>,
    );
    const select = screen.getByRole("combobox", { name: "Thème" });
    fireEvent.change(select, { target: { value: "dark" } });
    expect(window.localStorage.getItem("kora-theme")).toBe("dark");
    expect(document.documentElement).toHaveClass("dark");
    fireEvent.change(select, { target: { value: "light" } });
    expect(select).toHaveValue("light");
    expect(document.documentElement).not.toHaveClass("dark");
  });

  it("valeur inconnue en stockage : retour au système", () => {
    window.localStorage.setItem("kora-theme", "violet");
    render(<ThemeSelector labels={labels} />);
    expect(screen.getByRole("combobox", { name: "Thème" })).toHaveValue("system");
  });

  it("variante des pages publiques : liste native conservée avec ses icônes décoratives", () => {
    window.localStorage.setItem("kora-theme", "dark");
    const { container } = render(<ThemeSelector labels={labels} variant="pill" />);
    expect(screen.getByRole("combobox", { name: "Thème" })).toHaveValue("dark");
    expect(container.querySelectorAll("svg[aria-hidden]")).toHaveLength(2);
  });

  it("stockage refusé (navigation privée) : la préférence vaut pour la session", () => {
    const setItem = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("refusé");
    });
    render(<ThemeSelector labels={labels} />);
    expect(() => fireEvent.change(screen.getByRole("combobox", { name: "Thème" }), { target: { value: "dark" } })).not.toThrow();
    setItem.mockRestore();
  });
});
