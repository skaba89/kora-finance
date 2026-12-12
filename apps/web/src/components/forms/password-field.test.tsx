import { fireEvent, render, screen } from "@testing-library/react";
import { expect, test } from "vitest";

import { PasswordField } from "./password-field";

function renderField() {
  render(
    <form onSubmit={(event) => event.preventDefault()}>
      <PasswordField
        label="Mot de passe"
        name="password"
        showLabel="Afficher le mot de passe"
        hideLabel="Masquer le mot de passe"
      />
    </form>,
  );
}

test("affiche puis masque le mot de passe sans perdre la saisie", () => {
  renderField();
  const input = screen.getByLabelText("Mot de passe");
  fireEvent.change(input, { target: { value: "secret-de-test" } });
  expect(input).toHaveAttribute("type", "password");
  fireEvent.click(screen.getByRole("button", { name: "Afficher le mot de passe" }));
  expect(input).toHaveAttribute("type", "text");
  expect(input).toHaveValue("secret-de-test");
  fireEvent.click(screen.getByRole("button", { name: "Masquer le mot de passe" }));
  expect(input).toHaveAttribute("type", "password");
});

test("masque de nouveau le mot de passe à l'envoi du formulaire", () => {
  renderField();
  const input = screen.getByLabelText("Mot de passe");
  fireEvent.click(screen.getByRole("button", { name: "Afficher le mot de passe" }));
  fireEvent.submit(input.closest("form")!);
  expect(input).toHaveAttribute("type", "password");
});

test("expose aria-pressed et relie l'erreur au champ", () => {
  render(
    <form onSubmit={(event) => event.preventDefault()}>
      <PasswordField
        label="Mot de passe"
        name="password"
        showLabel="Afficher le mot de passe"
        hideLabel="Masquer le mot de passe"
        error="Mot de passe trop court."
      />
    </form>,
  );
  const input = screen.getByLabelText("Mot de passe");
  const toggle = screen.getByRole("button", { name: "Afficher le mot de passe" });
  expect(toggle).toHaveAttribute("aria-pressed", "false");
  expect(input).toHaveAttribute("aria-invalid", "true");
  expect(input).toHaveAttribute("aria-describedby", "champ-password-erreur");
  expect(screen.getByRole("alert")).toHaveTextContent("Mot de passe trop court.");
  fireEvent.click(toggle);
  expect(toggle).toHaveAttribute("aria-pressed", "true");
});
