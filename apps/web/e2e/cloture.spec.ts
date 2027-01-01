import { expect, test } from "@playwright/test";

import { ANNEE, createCompany, jour, jourAffiche, postEntry, registerAndLogin } from "./helpers";

test("verrouillage, clôture avec à-nouveaux, puis réouverture", async ({ page }) => {
  await registerAndLogin(page);
  const companyId = await createCompany(page, "Menuiserie de Kankan SARL");
  await postEntry(page, companyId, {
    journal: "VT — Ventes",
    date: jour("03-10"),
    label: "Vente de meubles",
    debit: "571",
    credit: "701",
    amount: "900000",
  });
  await page.goto(`/dossiers/${companyId}/parametres/exercices`);
  const enCours = page.getByRole("region", { name: new RegExp(`^01/01/${ANNEE}`) });

  // Verrouillage du premier trimestre.
  await enCours.getByLabel("Verrouiller jusqu'au").fill(jour("03-31"));
  await enCours.getByRole("button", { name: "Verrouiller" }).click();
  await expect(enCours.getByText(`Verrouillé jusqu'au ${jourAffiche("31/03")}`)).toBeVisible();

  // Clôture impossible tant que l'exercice suivant n'existe pas.
  await expect(enCours.getByText(/Créez d'abord l'exercice suivant/)).toBeVisible();
  await expect(enCours.getByText(/900\s000 GNF/)).toBeVisible();
  await page.getByLabel("Début").fill(`${ANNEE + 1}-01-01`);
  await page.getByLabel("Fin").fill(`${ANNEE + 1}-12-31`);
  await page.getByRole("button", { name: "Ajouter" }).click();

  page.once("dialog", (dialog) => void dialog.accept());
  await enCours.getByRole("button", { name: "Clôturer l'exercice" }).click();
  await expect(enCours.getByText(/Clôturé le/)).toBeVisible();

  // Les à-nouveaux portent la caisse et le bénéfice dans l'exercice suivant.
  await page.goto(`/dossiers/${companyId}/balance`);
  await page.getByLabel("Exercice").selectOption({ label: `01/01/${ANNEE + 1} – 31/12/${ANNEE + 1}` });
  await page.getByRole("button", { name: "Afficher" }).click();
  await expect(page.getByText("Balance équilibrée")).toBeVisible();
  const profit = page
    .locator("tr, li")
    .filter({ hasText: "Résultat net : bénéfice" })
    .filter({ visible: true });
  await expect(profit).toContainText("900 000 GNF");

  // Réouverture.
  await page.goto(`/dossiers/${companyId}/parametres/exercices`);
  page.once("dialog", (dialog) => void dialog.accept());
  await enCours.getByRole("button", { name: "Rouvrir l'exercice" }).click();
  await expect(enCours.getByText(`Verrouillé jusqu'au ${jourAffiche("31/03")}`)).toBeVisible();
});
