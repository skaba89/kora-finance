import { type Browser, expect, type Page, test } from "@playwright/test";

import { createCompany, jour, openCompanyMenu, postEntry, registerAndLogin, uniqueEmail } from "./helpers";

const ADMIN_EMAIL = "admin@recette.kora.gn";
const ADMIN_PASSWORD = "Recette-Plateforme-2026!";

async function nav(page: Page) {
  await openCompanyMenu(page);
  return page.getByRole("navigation").filter({ has: page.getByRole("searchbox", { name: "Rechercher un module" }) });
}

/** Active le module pour un dossier depuis l'administration de la plateforme. */
async function enableAnalytics(browser: Browser, name: string) {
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
}

/** V08c : module livré désactivé par défaut, activé par la plateforme puis utilisable. */
test("analytique : invisible par défaut, activée par la plateforme, ventilation exacte", async ({ page, browser }) => {
  test.slow();
  await registerAndLogin(page, uniqueEmail("analytique"));
  const name = `0 Analytique E2E ${Date.now().toString(36)} SARL`;
  const companyId = await createCompany(page, name);
  await postEntry(page, companyId, {
    journal: "AC — Achats",
    date: jour("02-10"),
    label: "Achat de marchandises",
    debit: "601",
    credit: "521",
    amount: "1001",
  });

  const menu = await nav(page);
  await expect(menu.getByRole("link", { name: "Analytique" })).toHaveCount(0);
  await page.goto(`/dossiers/${companyId}/analytique`);
  await expect(page.getByRole("heading", { name: "Page introuvable" })).toBeVisible();

  await enableAnalytics(browser, name);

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

/** P07-C : valeurs, modèle, ventilation, correction, marge, export ; lecteur sans écriture. */
test("analytique par axe : marge rapprochée du grand livre, correction historisée, lecteur en consultation", async ({ page, browser, baseURL }) => {
  test.slow();
  const readerContext = await browser.newContext({ baseURL });
  try {
    const reader = await readerContext.newPage();
    const readerEmail = await registerAndLogin(reader, uniqueEmail("lecteur-axe"), "Lecteur Axe");
    await registerAndLogin(page, uniqueEmail("axes"));
    const name = `0 Axes E2E ${Date.now().toString(36)} SARL`;
    const companyId = await createCompany(page, name);
    await postEntry(page, companyId, { journal: "AC — Achats", date: jour("02-10"), label: "Achat chantier", debit: "601", credit: "521", amount: "1001" });
    await enableAnalytics(browser, name);

    await page.goto(`/dossiers/${companyId}/analytique`);
    await page.getByRole("link", { name: "Par axe" }).click();
    await expect(page.getByText("Aucun axe. Créez par exemple SITE ou PROJET.")).toBeVisible();
    const axisForm = page.locator("form").filter({ has: page.getByRole("button", { name: "Créer l'axe" }) });
    await axisForm.getByRole("textbox", { name: "Code" }).fill("projet");
    await axisForm.getByRole("textbox", { name: "Libellé" }).fill("Projets");
    await axisForm.getByRole("button", { name: "Créer l'axe" }).click();
    await expect(page.getByRole("heading", { name: "Marge — axe PROJET" })).toBeVisible();

    const valueForm = page.locator("form").filter({ has: page.getByRole("button", { name: "Créer la valeur" }) });
    const setup = page.getByRole("region", { name: "Valeurs et modèles de l'axe PROJET" });
    for (const [code, label] of [["P1", "Pont"], ["P2", "Route"]] as const) {
      await valueForm.getByRole("textbox", { name: "Code" }).fill(code);
      await valueForm.getByRole("textbox", { name: "Libellé" }).fill(label);
      await valueForm.getByRole("button", { name: "Créer la valeur" }).click();
      await expect(setup.getByRole("listitem").filter({ hasText: `${code}${label}` })).toBeVisible();
    }

    await setup.getByText("Nouveau modèle").click();
    const templateForm = page.locator("form").filter({ has: page.getByRole("button", { name: "Créer le modèle" }) });
    await templateForm.getByRole("textbox", { name: "Nom du modèle" }).fill("Deux tiers");
    await templateForm.getByRole("spinbutton", { name: "P1 — Pont" }).fill("2");
    await templateForm.getByRole("spinbutton", { name: "P2 — Route" }).fill("1");
    await templateForm.getByRole("button", { name: "Créer le modèle" }).click();
    await expect(setup.getByText("P1 × 2 · P2 × 1")).toBeVisible();

    const line = page.locator("[data-axis-line]").filter({ hasText: "601" });
    await line.getByText("Ventiler cette ligne").click();
    await line.getByRole("combobox", { name: "Modèle de ventilation" }).selectOption({ label: "Deux tiers" });
    await line.getByRole("button", { name: "Ventiler sur l'axe" }).click();
    await expect(line).toContainText("Ventilée · version 1");

    // Ordinateur : lignes du tableau ; téléphone : fiches de la liste du même nom.
    const row = (text: string) => {
      const label = "Marge par valeur de l'axe PROJET";
      return page.getByRole("table", { name: label }).getByRole("row").or(page.getByRole("list", { name: label }).getByRole("listitem")).filter({ hasText: text });
    };
    await expect(row("Pont")).toContainText(/667/);
    await expect(row("Route")).toContainText(/334/);
    await expect(row("Total de l'axe")).toContainText(/1\s001/);
    await expect(page.getByText(/Rapproché du grand livre/)).toBeVisible();

    await line.getByRole("link", { name: "Historique et correction" }).click();
    await line.getByRole("spinbutton", { name: "P1 — Pont" }).fill("");
    await line.getByRole("textbox", { name: /Motif/ }).fill("Achat affecté à la route");
    await line.getByRole("button", { name: "Enregistrer la correction" }).click();
    await expect(line).toContainText("Ventilée · version 2");
    const history = line.getByRole("list", { name: "Historique des versions" });
    await expect(history).toContainText("Motif : Achat affecté à la route");
    await expect(history).toContainText("Ventilation initiale");
    await expect(row("Route")).toContainText(/1\s001/);

    const download = page.waitForEvent("download");
    await page.getByRole("group", { name: "Exporter la marge par axe" }).getByRole("link", { name: "Excel" }).click();
    expect((await download).suggestedFilename()).toMatch(/^analytique-axe-.*\.xlsx$/);

    await page.goto(`/dossiers/${companyId}/parametres/utilisateurs`);
    const add = page.locator("form").filter({ has: page.getByRole("button", { name: "Ajouter", exact: true }) });
    await add.getByLabel("Email").fill(readerEmail);
    await add.getByRole("combobox").selectOption("PME_LECTEUR");
    await add.getByRole("button", { name: "Ajouter" }).click();
    await expect(page.getByRole("cell", { name: /Lecteur Axe/ })).toBeVisible();

    await reader.goto(`/dossiers/${companyId}/analytique?vue=axes`);
    await expect(reader.getByRole("heading", { name: "Marge — axe PROJET" })).toBeVisible();
    await expect(reader.getByRole("button", { name: /Créer|Ventiler/ })).toHaveCount(0);
    await expect(reader.getByText("Ventiler cette ligne")).toHaveCount(0);
    await reader.getByRole("link", { name: "Historique", exact: true }).click();
    await expect(reader.getByRole("list", { name: "Historique des versions" })).toBeVisible();
    await expect(reader.getByRole("button", { name: "Enregistrer la correction" })).toHaveCount(0);
  } finally {
    await readerContext.close();
  }
});
