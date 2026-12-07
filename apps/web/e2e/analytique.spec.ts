import { expect, type Page, test } from "@playwright/test";

import { createCompany, postEntry, registerAndLogin, uniqueEmail } from "./helpers";

const ADMIN_EMAIL = "admin@recette.kora.gn";
const ADMIN_PASSWORD = "Recette-Plateforme-2026!";

async function nav(page: Page) {
  return page.getByRole("navigation").filter({ has: page.getByRole("searchbox", { name: "Rechercher un module" }) });
}

/** V08c : module livré désactivé par défaut, activé par la plateforme puis utilisable. */
test("analytique : invisible par défaut, activée par la plateforme, ventilation exacte", async ({ page, browser }) => {
  test.slow();
  await registerAndLogin(page, uniqueEmail("analytique"));
  const name = `0 Analytique E2E ${Date.now().toString(36)} SARL`;
  const companyId = await createCompany(page, name);
  await postEntry(page, companyId, {
    journal: "AC — Achats",
    date: "2026-02-10",
    label: "Achat de marchandises",
    debit: "601",
    credit: "521",
    amount: "1001",
  });

  const menu = await nav(page);
  await expect(menu.getByRole("link", { name: "Analytique" })).toHaveCount(0);
  await page.goto(`/dossiers/${companyId}/analytique`);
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
  const card = admin.locator("[data-slot=card]").filter({ has: admin.getByText("Comptabilité analytique", { exact: true }) });
  await card.getByRole("button", { name: "Activer" }).click();
  await expect(card.getByText("Actif", { exact: true })).toBeVisible();
  await adminContext.close();

  await page.goto(`/dossiers/${companyId}/analytique`);
  await expect(page.getByRole("heading", { level: 1, name: "Comptabilité analytique" })).toBeVisible();
  for (const [code, label] of [["ATL", "Atelier"], ["BTQ", "Boutique"]] as const) {
    await page.getByRole("textbox", { name: "Code" }).fill(code);
    await page.getByRole("textbox", { name: "Libellé" }).fill(label);
    await page.getByRole("button", { name: "Créer le centre" }).click();
    await expect(page.getByText(`${code}${label}`)).toBeVisible();
  }

  const line = page.locator("[data-line]").filter({ hasText: "601" });
  await expect(line).toContainText("À ventiler");
  await line.getByText("Ventiler cette ligne").click();
  await line.getByRole("spinbutton", { name: "ATL — Atelier" }).fill("2");
  await line.getByRole("spinbutton", { name: "BTQ — Boutique" }).fill("1");
  await line.getByRole("button", { name: "Ventiler" }).click();
  await expect(page.locator("[data-line]").filter({ hasText: "601" })).toContainText("Ventilée");

  // 1 001 × 2/3 et × 1/3 : plus forts restes, total conservé (667 + 334).
  const totals = page.getByRole("table", { name: "Totaux par centre" });
  await expect(totals.getByRole("row").filter({ hasText: "Atelier" })).toContainText(/667/);
  await expect(totals.getByRole("row").filter({ hasText: "Boutique" })).toContainText(/334/);

  // V08d : correction motivée ; la ligne passe en « correction 1 », totaux recalculés.
  const allocatedLine = page.locator("[data-line]").filter({ hasText: "601" });
  await allocatedLine.getByText("Corriger la ventilation").click();
  await allocatedLine.getByRole("spinbutton", { name: "BTQ — Boutique" }).fill("1");
  await allocatedLine.getByRole("textbox", { name: /Motif/ }).fill("Achat affecté à la boutique");
  await allocatedLine.getByRole("button", { name: "Enregistrer la correction" }).click();
  await expect(page.locator("[data-line]").filter({ hasText: "601" })).toContainText("correction 1");
  await expect(totals.getByRole("row").filter({ hasText: "Boutique" })).toContainText(/1\s001/);
  await expect(totals.getByRole("row").filter({ hasText: "Atelier" })).toHaveCount(0);

  // L13 : le tableau de bord indique que toutes les lignes sont ventilées.
  await page.goto(`/dossiers/${companyId}`);
  const steering = page.locator("[data-steering='analytique']");
  await expect(steering).toHaveAttribute("data-tone", "ok");
  await expect(steering).toContainText("1 / 1");
  await page.goto(`/dossiers/${companyId}/analytique`);

  const download = page.waitForEvent("download");
  await page.getByRole("link", { name: "Excel" }).click();
  expect((await download).suggestedFilename()).toMatch(/\.xlsx$/);
});
