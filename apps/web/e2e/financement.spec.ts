import { expect, type Page, test } from "@playwright/test";

import { createCompany, openCompanyMenu, registerAndLogin, uniqueEmail } from "./helpers";

const ADMIN_EMAIL = "admin@recette.kora.gn";
const ADMIN_PASSWORD = "Recette-Plateforme-2026!";
const INVALID = "Ce lien de consultation est invalide, expiré ou révoqué.";

async function nav(page: Page) {
  await openCompanyMenu(page);
  return page.getByRole("navigation").filter({ has: page.getByRole("searchbox", { name: "Rechercher un module" }) });
}

/**
 * L1 : dossier de financement figé, partagé à une banque sans compte par un lien
 * (jeton dans le fragment), consultations visibles par le dirigeant, révocation.
 */
test("dossier de financement : généré, partagé, consulté sans compte puis révoqué", async ({ page, browser }) => {
  test.slow();
  await registerAndLogin(page, uniqueEmail("financement"));
  // Nom commençant par « 0 » : en tête de la liste paginée de l'administration.
  const name = `0 Financement E2E ${Date.now().toString(36)} SARL`;
  const companyId = await createCompany(page, name);

  // Module livré mais désactivé par défaut.
  await expect((await nav(page)).getByRole("link", { name: "Dossier de financement" })).toHaveCount(0);
  await page.goto(`/dossiers/${companyId}/financement`);
  await expect(page.getByRole("heading", { name: "Page introuvable" })).toBeVisible();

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
  const card = admin.locator("[data-slot=card]").filter({ has: admin.getByText("Financement", { exact: true }) });
  await card.getByRole("button", { name: "Activer" }).click();
  await expect(card.getByText("Actif", { exact: true })).toBeVisible();
  await adminContext.close();

  // Génération : quatre documents figés.
  await page.goto(`/dossiers/${companyId}/financement`);
  await expect(page.getByRole("heading", { level: 1, name: "Dossier de financement" })).toBeVisible();
  await page.getByRole("button", { name: "Générer et figer" }).click();
  await expect(page.getByRole("status").getByText("Dossier de financement généré et figé.")).toBeVisible();
  const pack = page.locator("[data-funding-pack]");
  await expect(pack).toHaveCount(1);
  const synthese = page.waitForEvent("download");
  await pack.getByRole("link", { name: /Synthèse de financement/ }).click();
  expect((await synthese).suggestedFilename()).toMatch(/\.pdf$/);

  // Lien créé : affiché une seule fois, jeton dans le fragment.
  await pack.getByText("Partager ce dossier").click();
  await pack.getByRole("textbox", { name: /Destinataire/ }).fill("Banque E2E");
  await pack.getByRole("spinbutton", { name: /Validité/ }).fill("15");
  await pack.getByRole("button", { name: "Créer le lien" }).click();
  const linkField = page.locator("[data-funding-link] input");
  await expect(linkField).toBeVisible();
  const url = await linkField.inputValue();
  expect(url).toMatch(/\/partage#jeton=[A-Za-z0-9_-]{20,}$/);
  expect(new URL(url).search).toBe("");

  // Le tiers consulte sans compte et télécharge la balance.
  const guestContext = await browser.newContext();
  const guest = await guestContext.newPage();
  await guest.goto(url);
  await expect(guest.getByRole("heading", { level: 1, name: "Dossier de financement partagé" })).toBeVisible();
  await expect(guest.getByText(name)).toBeVisible();
  await expect(guest.getByText("Banque E2E")).toBeVisible();
  const balance = guest.waitForEvent("download");
  await guest.getByRole("listitem").filter({ hasText: "Balance générale" }).getByRole("button", { name: "Télécharger" }).click();
  expect((await balance).suggestedFilename()).toMatch(/\.xlsx$/);

  // Le dirigeant voit les deux consultations (ouverture + téléchargement).
  await page.goto(`/dossiers/${companyId}/financement`);
  const row = page.getByRole("row").filter({ hasText: "Banque E2E" });
  await expect(row.getByRole("cell", { name: "2", exact: true })).toBeVisible();
  await row.getByRole("link", { name: "Consultations" }).click();
  await expect(page.getByRole("cell", { name: "Ouverture du dossier" })).toBeVisible();
  await expect(page.getByRole("cell", { name: /Téléchargement : Balance générale/ })).toBeVisible();

  // Révocation définitive : le lien cesse de fonctionner.
  const revoke = page.waitForEvent("dialog").then(dialog => dialog.accept());
  await page.getByRole("row").filter({ hasText: "Banque E2E" }).getByRole("button", { name: "Révoquer" }).click();
  await revoke;
  await expect(page.getByRole("row").filter({ hasText: "Banque E2E" }).getByText("Révoqué")).toBeVisible();
  await guest.reload();
  await expect(guest.getByRole("alert").getByText(INVALID)).toBeVisible();

  // Lien incomplet (sans fragment) : message explicite, aucune requête.
  await guest.goto("/partage");
  await expect(guest.getByRole("alert").filter({ hasText: "Ce lien est incomplet" })).toBeVisible();
  await guestContext.close();
});
