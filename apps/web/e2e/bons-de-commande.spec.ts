import { expect, type Page, test } from "@playwright/test";
import { createCompany, registerAndLogin } from "./helpers";

/** Clique un bouton qui ouvre un window.confirm synchrone : l'attente du
 * dialogue est créée avant le clic et achevée après lui (voir CLAUDE.md). */
async function clickAndAccept(page: Page, name: string) {
  const dialog = page.waitForEvent("dialog").then((d) => d.accept());
  await page.getByRole("button", { name, exact: true }).click();
  await dialog;
}

test("bons de commande : brouillon, soumission numérotée, auto-validation tracée et facture issue", async ({ page }, testInfo) => {
  await registerAndLogin(page);
  const id = await createCompany(page, "Commerce des commandes");
  await page.goto(`/dossiers/${id}/tiers`);
  await page.getByRole("textbox", { name: "Nom / raison sociale" }).fill("Fournisseur de Kaloum");
  await page.getByRole("checkbox", { name: "Fournisseur", exact: true }).check();
  await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  await expect(page.getByRole("row").filter({ hasText: "Fournisseur de Kaloum" })).toBeVisible();

  // Accès depuis la page des achats.
  await page.goto(`/dossiers/${id}/achats`);
  await page.getByRole("navigation", { name: "Achats", exact: true }).getByRole("link", { name: "Bons de commande" }).click();
  await expect(page.getByRole("heading", { name: "Bons de commande", exact: true })).toBeVisible();

  const create = page.locator("#nouveau-bon");
  await create.getByRole("combobox", { name: "Fournisseur", exact: true }).selectOption({ label: "Fournisseur de Kaloum" });
  await create.getByRole("textbox", { name: "Référence (devis du fournisseur…)" }).fill("DEV-77");
  const line = create.getByRole("group", { name: "Ligne 1", exact: true });
  await line.getByLabel("Désignation").fill("Ciment 50 kg");
  await line.getByLabel("Quantité").fill("10");
  await line.getByLabel("Prix unitaire HT (unités)").fill("85000");
  await page.getByRole("button", { name: "Créer le brouillon" }).click();

  // Fiche du brouillon : non numéroté, modifiable, rien en comptabilité.
  await expect(page).toHaveURL(/\/achats\/commandes\/[0-9a-f-]{36}$/);
  await expect(page.getByRole("heading", { name: /Bons de commande — Brouillon/ })).toBeVisible();
  await expect(page.getByText("Ciment 50 kg")).toBeVisible();
  await expect(page.getByText(/850\s000 GNF/).first()).toBeVisible();

  await clickAndAccept(page, "Soumettre pour approbation");
  await expect(page.getByRole("heading", { name: /Bons de commande — BC-\d{4}-00001/ })).toBeVisible();

  // Seul approbateur du dossier : l'auto-validation est permise mais tracée.
  await page.getByRole("textbox", { name: "Commentaire (facultatif)" }).fill("Conforme au devis");
  await page.getByRole("button", { name: "Approuver", exact: true }).click();
  await expect(page.getByRole("note")).toContainText("Auto-validation");
  await expect(page.getByText("Conforme au devis")).toBeVisible();

  await clickAndAccept(page, "Créer la facture fournisseur");
  await expect(page.getByText("Brouillon de facture", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Créer la facture fournisseur", exact: true })).toHaveCount(0);
  await testInfo.attach("bon-de-commande", { body: await page.screenshot(), contentType: "image/png" });

  // La facture issue du bon apparaît dans les achats, en brouillon.
  await page.getByRole("link", { name: "Voir dans les achats" }).click();
  const invoice = page.getByRole("row").filter({ hasText: "Fournisseur de Kaloum" });
  await expect(invoice).toContainText(/850\s000 GNF/);
  await expect(invoice).toContainText("Brouillon");

  // Liste filtrée par statut.
  await page.goto(`/dossiers/${id}/achats/commandes?statut=APPROVED`);
  await expect(page.getByRole("link", { name: /BC-\d{4}-00001/ })).toBeVisible();
  await page.goto(`/dossiers/${id}/achats/commandes?statut=REJECTED`);
  await expect(page.getByText("Aucun bon de commande ne correspond à ces critères.")).toBeVisible();
});
