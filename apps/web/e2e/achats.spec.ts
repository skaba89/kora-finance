import { expect, test } from "@playwright/test";
import { createCompany, registerAndLogin } from "./helpers";

test("achats : brouillon fournisseur, préférences du tableau et accès à l'échéancier", async ({ page }, testInfo) => {
  await registerAndLogin(page);
  const id = await createCompany(page, "Commerce des achats");
  await page.goto(`/dossiers/${id}/tiers`);
  // Raccourci en haut de page vers le formulaire placé sous la liste.
  await page.getByRole("link", { name: "Nouveau tier", exact: true }).click();
  await expect(page).toHaveURL(/#fiche-tiers$/);
  await page.getByRole("textbox", { name: "Nom / raison sociale" }).fill("Fournisseur de Madina");
  await page.getByRole("checkbox", { name: "Fournisseur", exact: true }).check();
  await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  await expect(page.getByRole("row").filter({ hasText: "Fournisseur de Madina" })).toBeVisible();
  await page.goto(`/dossiers/${id}/achats`);
  await page.getByRole("link", { name: "Nouvelle facture d'achat (brouillon)" }).click();
  const create = page.locator("#nouvel-achat");
  const supplier = create.getByRole("combobox", { name: "Fournisseur", exact: true });
  await expect(supplier).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Tier fournisseur", exact: true })).toBeVisible();
  await expect(page.locator("#achat-document-fournisseur")).toHaveCount(1);
  await supplier.selectOption({ label: "Fournisseur de Madina" });
  const line = create.getByRole("group", { name: "Ligne 1", exact: true });
  await line.getByLabel("Désignation").fill("Marchandises");
  await line.getByLabel("Quantité").fill("1");
  await line.getByLabel("Prix unitaire HT (unités)").fill("850000");
  await page.getByRole("button", { name: "Créer le brouillon" }).click();
  const row = page.getByRole("row").filter({ hasText: "Fournisseur de Madina" });
  await expect(row).toContainText(/850\s000 GNF/);
  await expect(row).toContainText("Brouillon");
  await page.getByRole("combobox", { name: "Taille de page" }).selectOption("25");
  await page.getByRole("combobox", { name: "Densité du tableau" }).selectOption("compact");
  await page.getByRole("button", { name: "Filtrer", exact: true }).click();
  await expect(page).toHaveURL(/densite=compact/);
  await expect(row).toContainText(/850\s000 GNF/);
  await testInfo.attach("achats-premium", { body: await page.screenshot(), contentType: "image/png" });
  await page.getByRole("link", { name: "Réinitialiser les filtres" }).click();
  await expect(page.getByRole("combobox", { name: "Taille de page" })).toHaveValue("50");
  await expect(page.getByRole("combobox", { name: "Densité du tableau" })).toHaveValue("comfortable");
  await page.getByRole("combobox", { name: "Statut", exact: true }).selectOption("ISSUED");
  await page.getByRole("button", { name: "Filtrer", exact: true }).click();
  await expect(page.locator("#documents-achats")).toContainText("Aucun document d'achat à afficher.");
  await page.getByRole("link", { name: "Réinitialiser les filtres" }).click();
  await expect(row).toContainText(/850\s000 GNF/);
  await page.getByRole("navigation", { name: "Achats", exact: true }).getByRole("link", { name: "Échéancier fournisseurs" }).click();
  await expect(page.locator("#echeancier")).toContainText("Aucune dette non soldée");
});

test("F05b : une facture fournisseur enregistrée apparaît dans les dettes du pilotage", async ({ page }) => {
  await registerAndLogin(page);
  // Dossier et fournisseur avec leurs mentions fiscales (NIF, adresse).
  await page.goto("/dossiers/nouveau");
  await page.getByLabel("Raison sociale").fill("Dettes de Kaloum");
  await page.getByRole("textbox", { name: /^NIF/ }).fill("NIF-E2E-0003");
  await page.getByRole("textbox", { name: /^Adresse/ }).fill("Kaloum, Conakry");
  await page.getByRole("button", { name: "Créer" }).click();
  await expect(page).toHaveURL(/\/dossiers\/[0-9a-f-]{36}$/);
  const base = `/dossiers/${page.url().split("/").at(-1)}`;

  // Sans facture fournisseur enregistrée, rien à piloter : l'indicateur est absent.
  await expect(page.locator("[data-steering='budgets']")).toBeVisible();
  await expect(page.locator("[data-steering='fournisseurs']")).toHaveCount(0);

  await page.goto(`${base}/tiers`);
  await page.getByRole("textbox", { name: "Nom / raison sociale" }).fill("Grossiste de Kaloum");
  await page.getByRole("checkbox", { name: "Fournisseur", exact: true }).check();
  await page.getByRole("textbox", { name: "NIU / NCC / NIF", exact: true }).fill("NIU-E2E-0004");
  await page.getByRole("textbox", { name: "Adresse", exact: true }).fill("Port autonome, Conakry");
  await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  await expect(page.getByRole("row").filter({ hasText: "Grossiste de Kaloum" })).toBeVisible();

  await page.goto(`${base}/achats`);
  await page.getByRole("link", { name: "Nouvelle facture d'achat (brouillon)" }).click();
  const create = page.locator("#nouvel-achat");
  await create.getByRole("combobox", { name: "Fournisseur", exact: true }).selectOption({ label: "Grossiste de Kaloum" });
  const line = create.getByRole("group", { name: "Ligne 1", exact: true });
  await line.getByLabel("Désignation").fill("Marchandises");
  await line.getByLabel("Quantité").fill("1");
  await line.getByLabel("Prix unitaire HT (unités)").fill("400000");
  await page.getByRole("button", { name: "Créer le brouillon" }).click();
  const row = page.getByRole("row").filter({ hasText: "Grossiste de Kaloum" });
  await expect(row).toContainText("Brouillon");

  const confirmed = page.waitForEvent("dialog").then(dialog => dialog.accept());
  await row.getByRole("button", { name: "Enregistrer (émettre)", exact: true }).click();
  await confirmed;
  // Statut vérifié avant l'absence du bouton : pendant l'envoi, il change de libellé.
  await expect(row).toContainText("Émis");
  await expect(row.getByRole("button", { name: "Enregistrer (émettre)", exact: true })).toHaveCount(0);

  await page.goto(base);
  const item = page.locator("[data-steering='fournisseurs']");
  await expect(item).toBeVisible();
  // Tout l'acheté de la fenêtre reste dû : le DPO atteint la borne de 90 jours.
  await expect(item).toContainText("90 j");
  await expect(item).toContainText(/400\s000/);
  await expect(item).toContainText("DPO mesuré sur 90 jours.");
  await item.getByRole("link").click();
  await expect(page).toHaveURL(/\/achats#echeancier$/);
});
