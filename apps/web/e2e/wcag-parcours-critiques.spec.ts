import { expect, test } from "@playwright/test";

import { createCompany, registerAndLogin } from "./helpers";

/**
 * P14 — contrôles WCAG ciblés (landmarks + noms accessibles) sur les parcours
 * critiques. Desktop Chromium suffit ; pas de certification AA complète.
 */
test("connexion : landmark principal, labels et section nommée", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name === "mobile", "Recette desktop Chromium pour P14.");
  await page.goto("/connexion");
  await expect(page.getByRole("main")).toHaveCount(1);
  await expect(page.getByRole("heading", { level: 1, name: "Connexion" })).toBeVisible();
  await expect(
    page.getByRole("region", { name: "Connexion à Kora Finance Guinée" }),
  ).toBeVisible();
  await expect(page.getByLabel("Adresse email")).toBeVisible();
  await expect(page.getByLabel("Mot de passe")).toBeVisible();
  await expect(page.getByRole("button", { name: "Afficher le mot de passe" })).toBeVisible();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Aller au contenu principal", exact: true })).toBeFocused();
});

test("tableau de bord : région KPI et actions rapides nommées", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name === "mobile", "Recette desktop Chromium pour P14.");
  await registerAndLogin(page);
  const companyId = await createCompany(page, "WCAG Parcours Critiques SARL");
  await page.goto(`/dossiers/${companyId}`);
  await expect(page.getByRole("main")).toHaveCount(1);
  await expect(page.getByRole("heading", { level: 1, name: "WCAG Parcours Critiques SARL" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Tableau de bord" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Que voulez-vous enregistrer ?" })).toBeVisible();
  await expect(page.locator("#actions-rapides")).toBeVisible();
});
