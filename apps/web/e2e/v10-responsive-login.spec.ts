import { expect, test } from "@playwright/test";

for (const locale of ["fr", "en"]) {
  for (const width of [360, 768, 1440]) {
    test(`connexion ${locale} à ${width}px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await page.goto(`/${locale}/connexion`);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await expect(page.locator('input[type="email"]')).toBeVisible();
      await expect(page.locator('input[type="password"]')).toBeVisible();
      await expect.poll(() => page.evaluate(() =>
        document.documentElement.scrollWidth <= window.innerWidth + 1
      )).toBe(true);
      await page.locator('input[type="email"]').focus();
      await expect(page.locator('input[type="email"]')).toBeFocused();
    });
  }
}
