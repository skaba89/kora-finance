import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Field, SelectField } from "./field";

describe("Field (WCAG — liaison label / erreur)", () => {
  it("associe le label et relie l'aide puis l'erreur via aria-describedby", () => {
    render(
      <Field
        label="Adresse e-mail"
        name="email"
        hint="Format professionnel recommandé."
        error="Adresse e-mail invalide."
      />,
    );
    const input = screen.getByLabelText("Adresse e-mail");
    expect(input).toHaveAttribute("aria-invalid", "true");
    expect(input).toHaveAttribute("aria-describedby", "champ-email-aide champ-email-erreur");
    expect(document.getElementById("champ-email-aide")).toHaveTextContent("Format professionnel recommandé.");
    expect(screen.getByRole("alert")).toHaveTextContent("Adresse e-mail invalide.");
  });

  it("n'annonce pas d'invalidité sans erreur", () => {
    render(<Field label="Nom" name="full_name" />);
    const input = screen.getByLabelText("Nom");
    expect(input).not.toHaveAttribute("aria-invalid");
    expect(input).not.toHaveAttribute("aria-describedby");
  });
});

describe("SelectField", () => {
  it("relie l'erreur au contrôle natif", () => {
    render(
      <SelectField
        label="Journal"
        name="journal"
        error="Journal requis."
        options={[
          { value: "", label: "Choisir…" },
          { value: "VT", label: "Ventes" },
        ]}
      />,
    );
    const select = screen.getByLabelText("Journal");
    expect(select).toHaveAttribute("aria-invalid", "true");
    expect(select).toHaveAttribute("aria-describedby", "champ-journal-erreur");
    expect(screen.getByRole("alert")).toHaveTextContent("Journal requis.");
  });
});
