import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { PrepareBillingReminder } from "./prepare-reminder";

function openDialog() {
  render(
    <PrepareBillingReminder
      companyName="Djouma Distribution SARL"
      invoiceNumber="KF-2026-000001"
      dueDate="2026-12-01"
      remaining="100000"
      currency="GNF"
      locale="fr"
    />,
  );
  fireEvent.click(screen.getByRole("button", { name: "Préparer une relance" }));
}

describe("PrepareBillingReminder", () => {
  beforeEach(() => {
    // jsdom n'implémente pas showModal().
    HTMLDialogElement.prototype.showModal = function showModal() {
      this.setAttribute("open", "");
    };
  });
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it("copie le texte et le confirme", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    vi.stubGlobal("navigator", { clipboard: { writeText } });
    openDialog();
    fireEvent.click(screen.getByRole("button", { name: "Copier le texte" }));
    expect(await screen.findByRole("button", { name: "Copié" })).toBeTruthy();
    expect(writeText).toHaveBeenCalledWith(expect.stringContaining("KF-2026-000001"));
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("annonce l'échec et sélectionne le texte sans presse-papiers", async () => {
    vi.stubGlobal("navigator", {});
    openDialog();
    fireEvent.click(screen.getByRole("button", { name: "Copier le texte" }));
    expect((await screen.findByRole("alert")).textContent).toContain("Copie automatique indisponible");
    const textbox = screen.getByRole<HTMLTextAreaElement>("textbox", { name: "Texte de relance" });
    expect(document.activeElement).toBe(textbox);
    expect(textbox.selectionEnd).toBe(textbox.value.length);
    expect(screen.queryByRole("button", { name: "Copié" })).toBeNull();
  });
});
