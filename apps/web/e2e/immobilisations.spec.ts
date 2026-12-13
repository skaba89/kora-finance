import { expect, type Page, test } from "@playwright/test";

import { createCompany, openCompanyMenu, registerAndLogin, uniqueEmail } from "./helpers";

const ADMIN_EMAIL = "admin@recette.kora.gn";
const ADMIN_PASSWORD = "Recette-Plateforme-2026!";

async function nav(page: Page) {
  await openCompanyMenu(page);
  return page.getByRole("navigation").filter({ has: page.getByRole("searchbox", { name: "Rechercher un module" }) });
}

/** V09c : module livré désactivé par défaut, activé par l'administration plateforme. */
test("immobilisations : invisibles par défaut, activées par la plateforme puis utilisables", async ({ page, browser }) => {
  test.slow();
  await registerAndLogin(page, uniqueEmail("immo"));
  // Nom commençant par « 0 » : en tête de la liste paginée de l'administration.
  const name = `0 Immo E2E ${Date.now().toString(36)} SARL`;
  const companyId = await createCompany(page, name);

  const menu = await nav(page);
  await expect(menu.getByRole("link", { name: "Budgets" })).toBeVisible();
  await expect(menu.getByRole("link", { name: "Immobilisations" })).toHaveCount(0);
  await page.goto(`/dossiers/${companyId}/immobilisations`);
  await expect(page.getByRole("heading", { name: "Page introuvable" })).toBeVisible();

  // Activation par l'administrateur plateforme (jeu de recette `seed_platform_recette`).
  const adminContext = await browser.newContext();
  const admin = await adminContext.newPage();
  await admin.goto("/connexion");
  await admin.getByLabel("Adresse email").fill(ADMIN_EMAIL);
  await admin.getByLabel("Mot de passe").fill(ADMIN_PASSWORD);
  await admin.getByRole("button", { name: "Se connecter" }).click();
  await expect(admin).toHaveURL(/\/dossiers$/);
  await admin.goto("/administration/modules");
  await admin.getByRole("link", { name }).click();
  await expect(admin.getByRole("heading", { level: 2, name })).toBeVisible();
  const card = admin.locator("[data-slot=card]").filter({ has: admin.getByText("Immobilisations", { exact: true }) });
  await card.getByRole("button", { name: "Activer" }).click();
  await expect(card.getByText("Actif", { exact: true })).toBeVisible();
  await adminContext.close();

  // Le dirigeant voit le module et inscrit une immobilisation.
  await page.goto(`/dossiers/${companyId}/immobilisations`);
  await expect(page.getByRole("heading", { level: 1, name: "Immobilisations" })).toBeVisible();
  await expect(page.getByRole("status")).toHaveText("Aucune immobilisation inscrite.");
  await page.getByRole("textbox", { name: "Référence" }).fill("IMM-2026-001");
  await page.getByRole("textbox", { name: "Désignation" }).fill("Groupe électrogène 100 kVA");
  await page.getByLabel("Date d'acquisition").fill("2026-01-15");
  await page.getByRole("textbox", { name: /Coût d'acquisition/ }).fill("36 000 000");
  await page.getByRole("textbox", { name: /Valeur résiduelle/ }).fill("1 000 001");
  await page.getByRole("spinbutton", { name: /Durée/ }).fill("4");
  await page.getByRole("button", { name: "Enregistrer" }).click();
  await expect(page.getByText("Immobilisation enregistrée.")).toBeVisible();

  await page.getByRole("link", { name: /IMM-2026-001/ }).first().click();
  await expect(page.getByRole("heading", { level: 1, name: "IMM-2026-001 — Groupe électrogène 100 kVA" })).toBeVisible();
  // 34 999 999 GNF sur 4 périodes : le reste est réparti sur les premières, sans perte.
  await expect(page.getByText(/8\s750\s000/).filter({ visible: true }).first()).toBeVisible();
  await expect(page.getByText(/8\s749\s999/).filter({ visible: true }).first()).toBeVisible();

  const download = page.waitForEvent("download");
  await page.getByRole("link", { name: "Excel" }).click();
  expect((await download).suggestedFilename()).toMatch(/^amortissements-.*\.xlsx$/);
});
