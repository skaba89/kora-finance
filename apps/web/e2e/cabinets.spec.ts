import { expect, test, type Page } from "@playwright/test";

import { registerAndLogin, uniqueEmail } from "./helpers";

/** Suffixe unique court pour nommer les cabinets de chaque test. */
function uniqueSuffix(): string {
  return uniqueEmail("e2e").split("-")[1]!;
}

/** Crée un cabinet depuis l'écran dédié et renvoie son identifiant. */
async function createFirm(page: Page, name: string): Promise<string> {
  await page.goto("/cabinets/nouveau");
  await page.getByLabel("Nom du cabinet").fill(name);
  await page.getByRole("button", { name: "Créer", exact: true }).click();
  await expect(page).toHaveURL(/\/cabinets\/[0-9a-f-]{36}$/);
  return page.url().split("/").at(-1) as string;
}

test("un administrateur crée son cabinet et en voit le portefeuille vide", async ({ page }) => {
  await registerAndLogin(page);
  const name = `Cabinet ${uniqueSuffix()}`;
  const firmId = await createFirm(page, name);
  expect(firmId).toMatch(/^[0-9a-f-]{36}$/);

  await expect(page.getByRole("heading", { level: 1 })).toContainText(name);
  await expect(page.getByText("Aucun dossier client accessible pour le moment.")).toBeVisible();

  await page.goto("/cabinets");
  await expect(
    page.getByRole("heading", { level: 1, name: "Mes cabinets comptables" }),
  ).toBeVisible();
  const card = page.getByRole("link", { name: new RegExp(name) });
  await expect(card).toBeVisible();
  await expect(card.getByText("Administrateur")).toBeVisible();
});

test("l'administrateur ajoute un collaborateur qui voit le cabinet sans écrans d'administration", async ({
  page,
  browser,
}) => {
  await registerAndLogin(page);
  const name = `Cabinet ${uniqueSuffix()}`;
  const firmId = await createFirm(page, name);

  const collaborateur = await browser.newPage();
  const collaborateurEmail = await registerAndLogin(collaborateur, undefined, "Fatou Camara");

  await page.goto("/cabinets");
  await page.getByRole("link", { name: new RegExp(name) }).click();
  await page.getByRole("link", { name: "Gérer les membres du cabinet" }).click();
  await expect(
    page.getByRole("heading", { level: 1, name: "Collaborateurs du cabinet" }),
  ).toBeVisible();
  await expect(page.getByRole("heading", { name: "Membres du cabinet (1)" })).toBeVisible();

  await page.getByLabel("Adresse email").fill(collaborateurEmail);
  await page.getByRole("button", { name: "Ajouter le collaborateur" }).click();
  await expect(page.getByRole("heading", { name: "Membres du cabinet (2)" })).toBeVisible();
  await expect(page.getByText(collaborateurEmail)).toBeVisible();

  await collaborateur.goto("/cabinets");
  const card = collaborateur.getByRole("link", { name: new RegExp(name) });
  await expect(card).toBeVisible();
  await expect(card.getByText("Collaborateur")).toBeVisible();

  await collaborateur.goto(`/cabinets/${firmId}`);
  await expect(
    collaborateur.getByText("Uniquement les dossiers qui vous ont été affectés."),
  ).toBeVisible();
  await expect(
    collaborateur.getByRole("link", { name: "Gérer les membres du cabinet" }),
  ).toHaveCount(0);
  await expect(
    collaborateur.getByRole("link", { name: "Gérer les affectations des collaborateurs" }),
  ).toHaveCount(0);
});

test("les écrans d'administration restent interdits au collaborateur membre et au tiers", async ({
  page,
  browser,
}) => {
  await registerAndLogin(page);
  const name = `Cabinet ${uniqueSuffix()}`;
  const firmId = await createFirm(page, name);

  const collaborateur = await browser.newPage();
  const collaborateurEmail = await registerAndLogin(collaborateur, undefined, "Mamadou Bah");

  // Le collaborateur devient membre, mais reste non-administrateur.
  await page.goto(`/cabinets/${firmId}/membres`);
  await page.getByLabel("Adresse email").fill(collaborateurEmail);
  await page.getByRole("button", { name: "Ajouter le collaborateur" }).click();
  await expect(page.getByRole("heading", { name: "Membres du cabinet (2)" })).toBeVisible();

  for (const ecran of ["membres", "affectations"]) {
    await collaborateur.goto(`/cabinets/${firmId}/${ecran}`);
    await expect(collaborateur.getByRole("heading", { name: "Page introuvable" })).toBeVisible();
  }

  // Un tiers sans aucun lien avec le cabinet ne voit même pas son portefeuille.
  const tier = await browser.newPage();
  await registerAndLogin(tier, undefined, "Kadiatou Diallo");
  await tier.goto(`/cabinets/${firmId}`);
  await expect(tier.getByRole("heading", { name: "Page introuvable" })).toBeVisible();
  await expect(tier.getByText(name)).toHaveCount(0);
});

test("le retrait d'un collaborateur coupe ses accès après confirmation", async ({
  page,
  browser,
}) => {
  await registerAndLogin(page);
  const name = `Cabinet ${uniqueSuffix()}`;
  const firmId = await createFirm(page, name);

  const collaborateur = await browser.newPage();
  const collaborateurEmail = await registerAndLogin(collaborateur, undefined, "Ibrahima Sow");

  await page.goto(`/cabinets/${firmId}/membres`);
  await page.getByLabel("Adresse email").fill(collaborateurEmail);
  await page.getByRole("button", { name: "Ajouter le collaborateur" }).click();
  await expect(page.getByRole("heading", { name: "Membres du cabinet (2)" })).toBeVisible();

  // window.confirm est accepté pour valider le retrait.
  page.on("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Retirer du cabinet" }).click();
  await expect(page.getByRole("heading", { name: "Membres du cabinet (1)" })).toBeVisible();
  await expect(page.getByText(collaborateurEmail)).toHaveCount(0);

  await collaborateur.goto("/cabinets");
  await expect(collaborateur.getByText("Aucun cabinet associé à ce compte.")).toBeVisible();
  await expect(collaborateur.getByText(name)).toHaveCount(0);
});

test("la page d'affectations présente des états vides explicites", async ({ page, browser }) => {
  await registerAndLogin(page);
  const name = `Cabinet ${uniqueSuffix()}`;
  const firmId = await createFirm(page, name);

  await page.goto(`/cabinets/${firmId}/affectations`);
  await expect(
    page.getByRole("heading", { level: 1, name: "Affecter les collaborateurs" }),
  ).toBeVisible();
  await expect(
    page.getByText("Ajoutez d’abord un collaborateur au cabinet pour pouvoir l’affecter."),
  ).toBeVisible();

  const collaborateur = await browser.newPage();
  const collaborateurEmail = await registerAndLogin(collaborateur, undefined, "Aissatou Barry");

  await page.goto(`/cabinets/${firmId}/membres`);
  await page.getByLabel("Adresse email").fill(collaborateurEmail);
  await page.getByRole("button", { name: "Ajouter le collaborateur" }).click();
  await expect(page.getByRole("heading", { name: "Membres du cabinet (2)" })).toBeVisible();

  await page.goto(`/cabinets/${firmId}/affectations`);
  await expect(page.getByText("Aucun dossier client disponible dans le cabinet.")).toBeVisible();
  await expect(
    page.getByText("Aucun dossier n’est actuellement affecté à un collaborateur."),
  ).toBeVisible();
});
