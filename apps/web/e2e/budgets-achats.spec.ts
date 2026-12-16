import { expect, type Page, test } from "@playwright/test";
import { createCompany, registerAndLogin } from "./helpers";

/** Clique un bouton qui ouvre un window.confirm synchrone : l'attente du
 * dialogue est créée avant le clic et achevée après lui (voir CLAUDE.md). */
async function clickAndAccept(page: Page, name: string) {
  const dialog = page.waitForEvent("dialog").then((d) => d.accept());
  await page.getByRole("button", { name, exact: true }).click();
  await dialog;
}

test("budgets d'achat : engagement par un bon approuvé et dépassement justifié", async ({ page }, testInfo) => {
  await registerAndLogin(page);
  const id = await createCompany(page, "Commerce des budgets");
  await page.goto(`/dossiers/${id}/tiers`);
  await page.getByRole("textbox", { name: "Nom / raison sociale" }).fill("Quincaillerie de Matoto");
  await page.getByRole("checkbox", { name: "Fournisseur", exact: true }).check();
  await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  await expect(page.getByRole("row").filter({ hasText: "Quincaillerie de Matoto" })).toBeVisible();

  // Budget de 500 000 HT sur l'exercice ouvert.
  await page.goto(`/dossiers/${id}/achats/budgets`);
  await expect(page.getByRole("heading", { name: "Budgets d'achat", exact: true })).toBeVisible();
  await expect(page.getByText(/Aucune règle enregistrée/)).toBeVisible();
  await page.getByRole("textbox", { name: "Libellé", exact: true }).fill("Chantier Kindia");
  await page.getByRole("spinbutton", { name: "Montant HT (unités)" }).fill("500000");
  await page.getByRole("button", { name: "Créer le budget" }).click();
  await expect(page.getByRole("cell", { name: /Chantier Kindia/ }).first()).toBeVisible();

  // Bon de 850 000 HT rattaché au budget.
  await page.getByRole("link", { name: "Retour aux bons de commande" }).click();
  const create = page.locator("#nouveau-bon");
  await create.getByRole("combobox", { name: "Fournisseur", exact: true }).selectOption({ label: "Quincaillerie de Matoto" });
  await create.getByRole("combobox", { name: "Budget d'achat" }).selectOption({ index: 1 });
  const line = create.getByRole("group", { name: "Ligne 1", exact: true });
  await line.getByLabel("Désignation").fill("Tôles ondulées");
  await line.getByLabel("Quantité").fill("10");
  await line.getByLabel("Prix unitaire HT (unités)").fill("85000");
  await page.getByRole("button", { name: "Créer le brouillon" }).click();
  await expect(page).toHaveURL(/\/achats\/commandes\/[0-9a-f-]{36}$/);
  // Next garde la page précédente (masquée) dans le DOM : viser le champ de la fiche.
  await expect(page.locator("dd").filter({ hasText: "Chantier Kindia" })).toBeVisible();

  await clickAndAccept(page, "Soumettre pour approbation");
  await expect(page.getByRole("heading", { name: /BC-\d{4}-00001/ })).toBeVisible();

  // Dépassement : l'approbation sans justification est refusée par l'API.
  await page.getByRole("button", { name: "Approuver", exact: true }).click();
  await expect(page.getByRole("alert").filter({ hasText: "justifiez" })).toBeVisible();
  await page.getByRole("textbox", { name: "Commentaire (facultatif)" }).fill("Hausse du prix des tôles");
  await page.getByRole("button", { name: "Approuver", exact: true }).click();
  await expect(page.getByText(/Approuvé au-delà du budget disponible/)).toBeVisible();
  await testInfo.attach("bon-hors-budget", { body: await page.screenshot(), contentType: "image/png" });

  // Le budget apparaît dépassé.
  await page.goto(`/dossiers/${id}/achats/budgets`);
  await expect(page.getByText(/Dépassé/).first()).toBeVisible();
});
