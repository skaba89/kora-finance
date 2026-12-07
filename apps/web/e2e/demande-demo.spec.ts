import { expect, type Page, test } from "@playwright/test";

import { registerAndLogin, uniqueEmail } from "./helpers";

/** L15b : demande de démonstration depuis l'accueil public, suivie par la plateforme. */

const ADMIN_EMAIL = "admin@recette.kora.gn";
const ADMIN_PASSWORD = "Recette-Plateforme-2026!";

async function submitDemo(page: Page, company: string) {
  await page.goto("/");
  await page.getByRole("link", { name: "Demander une démonstration" }).first().click();
  await expect(page).toHaveURL(/#demo$/);
  const form = page.locator("#demo");
  await form.getByLabel("Nom et prénom", { exact: true }).fill("Mariama Diallo");
  await form.getByLabel("Entreprise", { exact: true }).fill(company);
  await form.getByLabel("Adresse email").fill(uniqueEmail("demo"));
  await form.getByLabel("Secteur d'activité").selectOption("commerce");
  await form.getByLabel("Taille de l'entreprise").selectOption("10-49");
  await form.getByLabel(/Votre besoin/).fill("Comptabilité SYSCOHADA et trésorerie Mobile Money.");
  await form.getByRole("checkbox").check();
  await form.getByRole("button", { name: "Envoyer la demande" }).click();
  await expect(form.getByRole("status")).toHaveText(/votre demande a bien été reçue/);
}

test("demande de démonstration : le consentement est obligatoire", async ({ page }) => {
  await page.goto("/#demo");
  const form = page.locator("#demo");
  await form.getByLabel("Nom et prénom", { exact: true }).fill("Test Consentement");
  await form.getByLabel("Entreprise", { exact: true }).fill("Sans consentement SARL");
  await form.getByLabel("Adresse email").fill(uniqueEmail("demo"));
  await form.getByLabel("Secteur d'activité").selectOption("services");
  await form.getByLabel("Taille de l'entreprise").selectOption("1-9");
  await form.getByRole("button", { name: "Envoyer la demande" }).click();
  // Validation native du navigateur : le formulaire n'est pas envoyé.
  await expect(form.getByRole("checkbox")).toHaveJSProperty("validity.valueMissing", true);
  await expect(form.getByRole("status")).toHaveCount(0);
});

test("demande de démonstration : reçue puis suivie par l'administration plateforme", async ({ page, browser }) => {
  test.skip(test.info().project.name !== "chromium", "Console d'administration : recette ordinateur uniquement.");
  const company = `Prospect E2E ${Date.now()}`;
  await submitDemo(page, company);

  // Un utilisateur ordinaire n'accède pas au suivi des prospects.
  const ordinary = await browser.newPage();
  await registerAndLogin(ordinary);
  await ordinary.goto("/administration/prospects");
  await expect(ordinary.getByRole("heading", { name: "Page introuvable" })).toBeVisible();
  await expect(ordinary.getByText(company)).toHaveCount(0);
  await ordinary.close();

  await page.goto("/connexion");
  await page.getByLabel("Adresse email").fill(ADMIN_EMAIL);
  await page.getByLabel("Mot de passe").fill(ADMIN_PASSWORD);
  await page.getByRole("button", { name: "Se connecter" }).click();
  await expect(page).toHaveURL(/\/dossiers$/);
  await page.goto("/administration/prospects?statut=NEW");
  const card = page.locator("[data-slot=card]").filter({ hasText: company });
  await expect(card).toContainText("Commerce et distribution");
  await expect(card).toContainText("Comptabilité SYSCOHADA");
  await card.getByLabel("Statut").selectOption("CONTACTED");
  await card.getByRole("button", { name: "Mettre à jour" }).click();
  // La fiche quitte le filtre « Nouvelle » une fois le statut enregistré.
  await expect(page.locator("[data-slot=card]").filter({ hasText: company })).toHaveCount(0);
  await page.goto("/administration/prospects?statut=CONTACTED");
  await expect(page.locator("[data-slot=card]").filter({ hasText: company })).toContainText("Contactée");
});
