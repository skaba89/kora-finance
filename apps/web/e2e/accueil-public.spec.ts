import { expect, test } from "@playwright/test";

import { registerAndLogin } from "./helpers";

test("accueil public : visiteur sans session, contenu honnête et accès au compte", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Pilotez vos finances. Accélérez votre croissance.");
  await expect(page.getByText("Illustration — données fictives")).toBeVisible();
  await expect(page.locator('[data-module="paie"]')).toContainText("En préparation");
  await expect(page.locator('[data-module="comptabilite"]')).toContainText("Disponible");
  await expect(page.locator("[data-offer]")).toHaveCount(4);
  await page.getByRole("link", { name: "Créer un compte" }).first().click();
  await expect(page).toHaveURL(/\/inscription$/);
});

test("accueil public : version anglaise sous /en, sans débordement horizontal", async ({ page }) => {
  for (const width of [360, 390, 768, 1024, 1440, 1920]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/en");
    await expect(page.locator("html")).toHaveAttribute("lang", "en");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Manage your finances. Accelerate your growth.");
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(overflow, `débordement à ${width}px`).toBeLessThanOrEqual(0);
  }
});

test("accueil public : une session active mène aux dossiers", async ({ page }) => {
  await registerAndLogin(page);
  await page.goto("/");
  await expect(page).toHaveURL(/\/dossiers/);
});

test("accueil public : robots.txt exclut l'espace connecté", async ({ request }) => {
  const robots = await request.get("/robots.txt");
  expect(robots.ok()).toBe(true);
  const body = await robots.text();
  expect(body).toContain("Disallow: /dossiers");
  expect(body).toContain("Allow: /");
});

test("accueil public : contenu rendu sans JavaScript (pas de squelette de chargement)", async ({ browser }) => {
  const context = await browser.newContext({ javaScriptEnabled: false });
  const page = await context.newPage();
  await page.goto("/fr");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Pilotez vos finances. Accélérez votre croissance.");
  await expect(page.locator("#demo").getByRole("button", { name: "Envoyer la demande" })).toBeVisible();
  await context.close();
});
