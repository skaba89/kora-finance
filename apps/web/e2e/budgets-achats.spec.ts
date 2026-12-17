import { expect, type Page, test } from "@playwright/test";
import { createCompany, registerAndLogin } from "./helpers";

/** Clique un bouton qui ouvre un window.confirm synchrone : l'attente du
 * dialogue est créée avant le clic et achevée après lui (voir CLAUDE.md). */
async function clickAndAccept(page: Page, name: string) {
  const dialog = page.waitForEvent("dialog").then((d) => d.accept());
  await page.getByRole("button", { name, exact: true }).click();
  await dialog;
}

test("engagements : un bon approuvé engage le budget de charges V07, dépassement justifié", async ({ page }, testInfo) => {
  test.slow();
  await registerAndLogin(page);
  const id = await createCompany(page, "Commerce des budgets");
  await page.goto(`/dossiers/${id}/tiers`);
  await page.getByRole("textbox", { name: "Nom / raison sociale" }).fill("Quincaillerie de Matoto");
  await page.getByRole("checkbox", { name: "Fournisseur", exact: true }).check();
  await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  await expect(page.getByRole("row").filter({ hasText: "Quincaillerie de Matoto" })).toBeVisible();

  // Budget de charges de 500 000 sur le compte 601, créé dans l'écran Budgets (V07).
  await page.goto(`/dossiers/${id}/budgets`);
  const accounts = page.getByRole("combobox", { name: "Compte de charges" });
  const value = await accounts.locator("option", { hasText: /^601 / }).first().getAttribute("value");
  await accounts.selectOption(value ?? "");
  await page.getByRole("textbox", { name: /Montant annuel/ }).fill("500 000");
  await page.getByRole("button", { name: "Enregistrer le budget" }).click();
  await expect(page.locator("[data-budget='601']")).toBeVisible();

  // Le même budget apparaît côté achats, sans engagement.
  await page.goto(`/dossiers/${id}/achats/budgets`);
  await expect(page.getByRole("heading", { name: "Engagements budgétaires", exact: true })).toBeVisible();
  await expect(page.getByText(/Aucune règle enregistrée/)).toBeVisible();
  await expect(page.getByRole("cell", { name: /^601 – / }).first()).toBeVisible();

  // Bon de 850 000 HT rattaché au budget.
  await page.getByRole("link", { name: "Retour aux bons de commande" }).click();
  const create = page.locator("#nouveau-bon");
  await create.getByRole("combobox", { name: "Fournisseur", exact: true }).selectOption({ label: "Quincaillerie de Matoto" });
  await create.getByRole("combobox", { name: "Budget de charges" }).selectOption({ index: 1 });
  const line = create.getByRole("group", { name: "Ligne 1", exact: true });
  await line.getByLabel("Désignation").fill("Tôles ondulées");
  await line.getByLabel("Quantité").fill("10");
  await line.getByLabel("Prix unitaire HT (unités)").fill("85000");
  await page.getByRole("button", { name: "Créer le brouillon" }).click();
  await expect(page).toHaveURL(/\/achats\/commandes\/[0-9a-f-]{36}$/);
  // Next garde la page précédente (masquée) dans le DOM : viser le champ de la fiche.
  await expect(page.locator("dd").filter({ hasText: /^601 – / })).toBeVisible();

  await clickAndAccept(page, "Soumettre pour approbation");
  await expect(page.getByRole("heading", { name: /BC-\d{4}-00001/ })).toBeVisible();

  // Dépassement : l'approbation sans justification est refusée par l'API.
  await page.getByRole("button", { name: "Approuver", exact: true }).click();
  await expect(page.getByRole("alert").filter({ hasText: "justifiez" })).toBeVisible();
  await page.getByRole("textbox", { name: "Commentaire (facultatif)" }).fill("Hausse du prix des tôles");
  await page.getByRole("button", { name: "Approuver", exact: true }).click();
  await expect(page.getByText(/Approuvé au-delà du budget disponible/)).toBeVisible();
  await testInfo.attach("bon-hors-budget", { body: await page.screenshot(), contentType: "image/png" });

  // Le budget apparaît dépassé côté achats, et l'écran Budgets montre l'engagé.
  await page.goto(`/dossiers/${id}/achats/budgets`);
  await expect(page.getByText(/Dépassé/).first()).toBeVisible();
  await page.goto(`/dossiers/${id}/budgets`);
  const card = page.locator("[data-budget='601']");
  await expect(card).toContainText("Engagé (bons de commande)");
  await expect(card).toContainText(/850\s000/);
  await expect(card).toContainText(/-350\s000|−350\s000/);

  // L08 : le cockpit signale le budget dépassé par l'engagement, alors que le grand
  // livre ne porte encore aucune charge.
  await page.goto(`/dossiers/${id}`);
  const engagements = page.locator("[data-steering='engagements']");
  await expect(engagements).toHaveAttribute("data-tone", "danger");
  await expect(engagements).toContainText("1 budget(s) dépassé(s) en comptant les engagements.");
  await expect(engagements).toContainText(/Engagé non comptabilisé : 850\s000/);
  await expect(engagements.getByRole("link")).toHaveAttribute("href", /\/achats\/budgets$/);
});
