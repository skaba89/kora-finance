import { readFile } from "node:fs/promises";

import { expect, test } from "@playwright/test";

import { ANNEE, createCompany, jour, postEntry, registerAndLogin } from "./helpers";

test("téléchargement de la balance en PDF et des états financiers en Excel", async ({ page }) => {
  await registerAndLogin(page);
  const companyId = await createCompany(page, "Café de Labé SARL");
  await postEntry(page, companyId, {
    journal: "VT — Ventes",
    date: jour("02-15"),
    label: "Ventes de café",
    debit: "571",
    credit: "701",
    amount: "450000",
  });

  await page.goto(`/dossiers/${companyId}/balance`);
  const balanceExport = page.getByRole("group", { name: "Exporter" });
  const pdfDownload = page.waitForEvent("download");
  await balanceExport.getByRole("link", { name: "PDF" }).click();
  const pdf = await pdfDownload;
  expect(pdf.suggestedFilename()).toBe(`balance-cafe-de-labe-sarl-${ANNEE}0101-${ANNEE}1231.pdf`);
  const pdfContent = await readFile((await pdf.path())!);
  expect(pdfContent.subarray(0, 5).toString()).toBe("%PDF-");

  await page.goto(`/dossiers/${companyId}/etats-financiers`);
  const xlsxDownload = page.waitForEvent("download");
  await page.getByRole("group", { name: "Exporter" }).getByRole("link", { name: "Excel" }).click();
  const xlsx = await xlsxDownload;
  expect(xlsx.suggestedFilename()).toMatch(/^etats-financiers-.*\.xlsx$/);
  const xlsxContent = await readFile((await xlsx.path())!);
  expect(xlsxContent.subarray(0, 2).toString()).toBe("PK"); // archive OOXML
});

test("L16b : balance préparée en arrière-plan par le worker, suivie puis téléchargée", async ({ page }) => {
  test.slow();
  await registerAndLogin(page);
  const companyId = await createCompany(page, "Boulangerie de Kindia SARL");
  await postEntry(page, companyId, {
    journal: "VT — Ventes",
    date: jour("03-02"),
    label: "Ventes de pain",
    debit: "571",
    credit: "701",
    amount: "120000",
  });

  await page.goto(`/dossiers/${companyId}/balance`);
  await page.getByRole("combobox", { name: "Format" }).selectOption("xlsx");
  await page.getByRole("button", { name: "Préparer en arrière-plan" }).click();
  await expect(page.getByText(/Export mis en préparation/)).toBeVisible();

  await page.getByRole("link", { name: "Voir les exports préparés" }).click();
  await expect(page).toHaveURL(/\/exports-prepares$/);
  const job = page.locator("[data-export-job='balance']").first();
  // La page se rafraîchit seule tant que la préparation est en cours.
  await expect(job).toHaveAttribute("data-status", "succeeded", { timeout: 60_000 });
  await expect(job).toContainText("Balance générale · Excel");
  await expect(job).toContainText("Terminé");

  const download = page.waitForEvent("download");
  await job.getByRole("link", { name: "Télécharger" }).click();
  const file = await download;
  expect(file.suggestedFilename()).toBe(`balance-boulangerie-de-kindia-sarl-${ANNEE}0101-${ANNEE}1231.xlsx`);
  const content = await readFile((await file.path())!);
  expect(content.subarray(0, 2).toString()).toBe("PK");

  // Un identifiant invalide ou inconnu ne donne rien.
  expect((await page.request.get(`/dossiers/${companyId}/exports-prepares/x/fichier`)).status()).toBe(404);
  const unknown = await page.request.get(`/dossiers/${companyId}/exports-prepares/00000000-0000-4000-8000-000000000000/fichier`);
  expect(unknown.status()).toBe(404);
});

test("une demande d'export invalide est refusée proprement", async ({ page }) => {
  await registerAndLogin(page);
  const companyId = await createCompany(page, "Atelier de Mamou SARL");
  const response = await page.request.get(`/dossiers/${companyId}/exports/balance?format=csv`);
  expect(response.status()).toBe(400);
});
