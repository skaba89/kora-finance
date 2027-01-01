import { expect, test } from "@playwright/test";

import { createCompany, jour, openCompanyMenu, postEntry, registerAndLogin } from "./helpers";

test("revue automatique : doublon probable et caisse créditrice signalés, rien n'est modifié (L5a)", async ({ page }) => {
  test.setTimeout(120_000);
  await registerAndLogin(page);
  const companyId = await createCompany(page, "Revue automatique Guinée");

  await page.goto(`/dossiers/${companyId}/revue`);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Revue automatique");
  await expect(page.getByRole("status").filter({ hasText: "Aucun point à vérifier sur cette période." })).toBeVisible();
  // P2-08 : contrôle d'intégrité de l'exercice, réussi sur un dossier sain.
  const integrity = page.getByRole("region", { name: "Intégrité des données de l'exercice" });
  await expect(integrity.getByRole("status")).toHaveText("Les 6 contrôles d'intégrité sont réussis.");
  // P2-08b : passage manuel conservé dans l'historique.
  const history = page.getByRole("region", { name: "Historique des contrôles" });
  await expect(history.getByText("Aucun contrôle conservé pour cet exercice.")).toBeVisible();
  await history.getByRole("button", { name: "Lancer le contrôle et le conserver" }).click();
  const runs = history.getByRole("list", { name: "Historique des contrôles d'intégrité" });
  await expect(runs.getByRole("listitem")).toHaveCount(1);
  await expect(runs.getByRole("listitem")).toContainText("Manuel");
  await expect(runs.getByRole("listitem")).toContainText("Réussi");

  // Même achat saisi deux fois, payé en espèces sans entrée de caisse préalable.
  const achat = { journal: "AC — Achats", date: jour("03-05"), label: "Achat de ciment", debit: "601", credit: "571", amount: "250 000" };
  await postEntry(page, companyId, achat);
  await postEntry(page, companyId, achat);

  await openCompanyMenu(page);
  await page.getByRole("link", { name: "Revue automatique", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Revue automatique");
  await expect(page.getByText(/sans intelligence artificielle générative/)).toBeVisible();

  const cash = page.getByRole("region", { name: "Caisse au solde créditeur" });
  await expect(cash).toContainText("Important");
  await expect(cash.getByRole("listitem")).toContainText(/571.*Caisse/);
  await expect(cash.getByRole("listitem")).toContainText(/500\s000 GNF C/);

  const duplicates = page.getByRole("region", { name: "Écritures en double probables" });
  await expect(duplicates).toContainText("1 groupe(s) d'écritures");
  await expect(duplicates.getByRole("link", { name: "Achat de ciment" })).toHaveCount(2);

  // Le constat mène à l'écriture ; la revue n'a rien créé ni modifié.
  await duplicates.getByRole("link", { name: "Achat de ciment" }).first().click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Achat de ciment");
  await page.goto(`/dossiers/${companyId}/ecritures?statut=DRAFT`);
  await expect(page.getByText("Aucune écriture pour ces critères.")).toBeVisible();
});
