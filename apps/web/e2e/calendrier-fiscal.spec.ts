import { expect, test } from "@playwright/test";

import { createCompany, registerAndLogin, uniqueEmail } from "./helpers";

/** P09-D : calendrier fiscal préparatoire — lecture seule. */
test("calendrier fiscal : RTS sourcée, TVA sans date inventée", async ({ page }) => {
  await registerAndLogin(page, uniqueEmail("fiscal-cal"));
  const companyId = await createCompany(page, "Calendrier fiscal E2E SARL");

  await page.goto(`/dossiers/${companyId}/calendrier-fiscal?year=2026&month=11`);
  await expect(page.getByRole("heading", { level: 1, name: "Calendrier fiscal" })).toBeVisible();
  await expect(page.getByRole("alert").filter({ hasText: /Préparation indicative/i })).toBeVisible();
  await expect(page.getByText(/ne sont pas certifiés/i)).toBeVisible();
  await expect(page.getByText(/calcul certifié|résultat certifié|montant certifié/i)).toHaveCount(0);

  await expect(page.locator("[data-obligation='RTS_VERSEMENT']")).toContainText(/Échéance sourcée/);
  await expect(page.locator("[data-obligation='TVA_RAPPEL']")).toContainText(/Échéance non sourcée/);
  await expect(page.locator("[data-pack='TVA']")).toContainText(/Émission bloquée/);
  await expect(page.locator("[data-review='TVA_TAUX_NORMAL']")).toContainText(/Non revue/);
  await expect(page.getByText(/ne persiste pas encore de validation humaine/i)).toBeVisible();
});
