import { expect, test } from "@playwright/test";

import { createCompany, registerAndLogin, uniqueEmail } from "./helpers";

/** P09-C : écran de simulation fiscale en lecture seule. */
test("simulation fiscale : catalogue et TVA sans écriture", async ({ page }) => {
  await registerAndLogin(page, uniqueEmail("fiscal-sim"));
  const companyId = await createCompany(page, "Simulation fiscale E2E SARL");

  await page.goto(`/dossiers/${companyId}/simulation-fiscale?on=2026-12-01`);
  await expect(page.getByRole("heading", { level: 1, name: "Simulation fiscale" })).toBeVisible();
  await expect(page.getByRole("alert").filter({ hasText: /Simulation indicative/i })).toBeVisible();
  // Disclaimer négatif attendu ; aucune affirmation « … certifié ».
  await expect(page.getByText(/ne sont pas certifiés/i)).toBeVisible();
  await expect(page.getByText(/calcul certifié|résultat certifié|montant certifié/i)).toHaveCount(0);
  await expect(page.locator("[data-rule='TVA_TAUX_NORMAL']")).toContainText("Source officielle");
  await expect(page.locator("[data-rule='CNSS_SALARIE']")).toContainText("Source secondaire");
  await expect(page.locator("[data-rule='CNSS_BRANCHES']")).toContainText("Non vérifiée");

  // CardTitle est un <div>, pas un heading : cibler le formulaire TVA via le champ name=base.
  const vatForm = page.locator("form").filter({ has: page.locator('input[name="base"]') });
  await vatForm.getByLabel(/Base hors taxe/).fill("1000000");
  await vatForm.getByRole("button", { name: "Simuler" }).click();
  await expect(page.locator("[data-simulation='vat']")).toContainText(/180\s?000/);
  await expect(page.getByRole("alert").filter({ hasText: /Simulation indicative/i })).toBeVisible();
});
