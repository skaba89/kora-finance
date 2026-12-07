import { expect, test } from "@playwright/test";

import { createCompany, postEntry, registerAndLogin, uniqueEmail } from "./helpers";

/** V07d : budget créé, dépassement signalé, révision auditée, réalisé mensuel. */
test("budgets : dépassement signalé, révision avec motif et réalisé mensuel", async ({ page }) => {
  test.slow();
  await registerAndLogin(page, uniqueEmail("budget"));
  const companyId = await createCompany(page, "Budgets E2E SARL");
  await postEntry(page, companyId, {
    journal: "AC — Achats",
    date: "2026-02-10",
    label: "Achat de marchandises",
    debit: "601",
    credit: "521",
    amount: "1500000",
  });

  await page.goto(`/dossiers/${companyId}/budgets`);
  const accounts = page.getByRole("combobox", { name: "Compte de charges" });
  const value = await accounts.locator("option", { hasText: /^601 / }).first().getAttribute("value");
  await accounts.selectOption(value ?? "");
  await page.getByRole("textbox", { name: /Montant annuel/ }).fill("1 000 000");
  await page.getByRole("button", { name: "Enregistrer le budget" }).click();

  const card = page.locator("[data-budget='601']");
  await expect(card).toContainText("Dépassé");
  await expect(page.getByRole("alert").filter({ hasText: "dépassé" })).toBeVisible();

  // L13 : le tableau de bord signale le dépassement et mène à l'écran Budgets.
  await page.goto(`/dossiers/${companyId}`);
  const steering = page.locator("[data-steering='budgets']");
  await expect(steering).toHaveAttribute("data-tone", "danger");
  await expect(steering).toContainText("1 budget(s) dépassé(s).");
  await steering.getByRole("link").click();
  await expect(page).toHaveURL(/\/budgets$/);

  await card.getByText("Réviser ce budget").click();
  await card.getByRole("textbox", { name: /Nouveau montant annuel/ }).fill("6 000 000");
  await card.getByRole("textbox", { name: /Motif/ }).fill("Extension de la gamme de produits");
  await card.getByRole("button", { name: "Enregistrer la révision" }).click();
  await expect(page.locator("[data-budget='601']")).toContainText("Révision 1");
  await expect(page.locator("[data-budget='601']")).not.toContainText("Dépassé");

  const monthly = page.getByRole("table", { name: "Réalisé mensuel des comptes budgétés" });
  await expect(monthly.getByRole("columnheader", { name: "2026-02" })).toBeVisible();
  await expect(monthly.getByRole("row").filter({ hasText: "601" })).toContainText(/1\s500\s000/);
});
