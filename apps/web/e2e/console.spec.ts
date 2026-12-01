import { expect, test } from "@playwright/test";

/** Aucune violation de CSP ni erreur JavaScript sur les pages publiques. */
test("pas d'erreur dans la console du navigateur", async ({ page }) => {
  const errors: string[] = [];
  page.on("console", (m) => {
    if (m.type() === "error") errors.push(m.text());
  });
  page.on("pageerror", (e) => errors.push(e.message));
  for (const path of ["/connexion", "/inscription", "/hors-connexion"]) {
    await page.goto(path);
    await page.waitForLoadState("networkidle");
  }
  expect(errors).toEqual([]);
});

/** Le logo public ne doit pas être redirigé vers /connexion par le proxy. */
test("logo KFG public : image accessible et affichée sans session", async ({ page, request }) => {
  const response = await request.get("/brand/kfg-officiel.webp", { maxRedirects: 0 });
  expect(response.status()).toBe(200);
  expect(response.headers()["content-type"]).toContain("image/webp");

  await page.goto("/connexion");
  const logo = page.getByRole("img", { name: /KFG/i });
  await expect(logo).toBeVisible();
  await expect.poll(() =>
    logo.evaluate((img) => img instanceof HTMLImageElement && img.complete && img.naturalWidth > 0),
  ).toBe(true);
});
