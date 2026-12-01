import { expect, test } from "@playwright/test";

test("connexion V2 : identité KFG, sans texte de marque dans l'en-tête", async ({ page }) => {
  await page.goto("/connexion");
  await expect(page.getByRole("banner")).not.toContainText("Kora Finance");
  await expect(page.getByRole("img", { name: /Logo officiel KFG/ })).toBeVisible();
  await expect(page.getByText("Conçu et développé par l’équipe DSIG Consulting")).toBeVisible();
  await expect(page.getByRole("link", { name: "DSIG Consulting" })).toHaveAttribute("href", "https://dsig-consulting.com");
});

test("connexion V2 : sélecteur FR/EN au clavier, retour sur la même page", async ({ page }) => {
  await page.goto("/connexion?inscrit=1");
  const english = page.getByRole("button", { name: "Langue : English" });
  await english.focus();
  await page.keyboard.press("Enter");
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await expect(page).toHaveURL(/\/connexion\?inscrit=1$/);
  await page.getByRole("button", { name: "Language : Français" }).click();
  await expect(page.locator("html")).toHaveAttribute("lang", "fr");
});

test("connexion V2 : afficher et masquer le mot de passe au clavier", async ({ page }) => {
  await page.goto("/connexion");
  const password = page.getByLabel("Mot de passe");
  await password.fill("secret-de-test");
  await password.press("Tab");
  const toggle = page.getByRole("button", { name: "Afficher le mot de passe" });
  await expect(toggle).toBeFocused();
  await expect(async () => {
    await page.keyboard.press("Enter");
    await expect(password).toHaveAttribute("type", "text", { timeout: 500 });
  }).toPass();
  await expect(password).toHaveValue("secret-de-test");
  await page.keyboard.press("Enter");
  await expect(password).toHaveAttribute("type", "password");
});
