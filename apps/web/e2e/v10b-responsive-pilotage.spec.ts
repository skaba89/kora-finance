import axe, { type AxeResults } from "axe-core";
import { expect, test, type Page, type TestInfo } from "@playwright/test";

import { createCompany, jour, postEntry, registerAndLogin } from "./helpers";

/**
 * V10b : qualification responsive et accessibilité des écrans livrés en décembre
 * (budgets V07d, panneau Pilotage L13, formulaire de démonstration L15b).
 * Données fictives ; aucune donnée métier jointe aux rapports.
 */
const widths = [360, 390, 768, 1024, 1440];
// Règles bloquantes : noms accessibles et structure ; les autres anomalies sont publiées.
const blocking = ["label", "button-name", "link-name", "select-name", "duplicate-id-aria", "aria-valid-attr-value", "nested-interactive", "label-content-name-mismatch", "list", "listitem"];

async function expectReflow(page: Page, name: string, testInfo: TestInfo) {
  for (const width of widths) {
    await page.setViewportSize({ width, height: 900 });
    await expect
      .poll(() => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), { message: `${name} : défilement horizontal à ${width}px` })
      .toBeLessThanOrEqual(1);
    if (width === 360 || width === 1440) {
      await testInfo.attach(`${name}-${width}`, { body: await page.screenshot(), contentType: "image/png" });
    }
  }
}

async function audit(page: Page, name: string, testInfo: TestInfo) {
  await page.addScriptTag({ content: axe.source });
  const result = (await page.evaluate(async () => {
    const engine = (window as unknown as { axe: typeof import("axe-core") }).axe;
    return engine.run({ runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"] } });
  })) as AxeResults;
  const report = {
    version: result.testEngine.version,
    passedRules: result.passes.length,
    violations: result.violations.map(({ id, impact, nodes }) => ({ id, impact, count: nodes.length })),
  };
  await testInfo.attach(`axe-${name}`, { body: JSON.stringify(report, null, 2), contentType: "application/json" });
  expect(report.passedRules).toBeGreaterThan(0);
  expect(report.violations.filter(({ id }) => blocking.includes(id)), `${name} : régression d'accessibilité`).toEqual([]);
}

test("budgets et panneau Pilotage : reflow de 360 à 1440 px et accessibilité", async ({ page }, testInfo) => {
  test.slow();
  await registerAndLogin(page);
  const companyId = await createCompany(page, "Responsive Pilotage SARL");
  await postEntry(page, companyId, { journal: "AC — Achats", date: jour("02-10"), label: "Achat de fournitures", debit: "601", credit: "521", amount: "250000" });

  await page.goto(`/dossiers/${companyId}/budgets`);
  const accounts = page.getByRole("combobox", { name: "Compte de charges" });
  const value = await accounts.locator("option", { hasText: /^601 / }).first().getAttribute("value");
  await accounts.selectOption(value ?? "");
  await page.getByRole("textbox", { name: /Montant annuel/ }).fill("100 000");
  await page.getByRole("button", { name: "Enregistrer le budget" }).click();
  await expect(page.locator("[data-budget='601']")).toContainText("Dépassé");
  // Formulaire de révision déplié : champs compris dans le reflow et l'audit.
  await page.locator("[data-budget='601']").getByText("Réviser ce budget").click();
  await expectReflow(page, "budgets", testInfo);
  await audit(page, "budgets", testInfo);

  await page.goto(`/dossiers/${companyId}`);
  await expect(page.locator("[data-steering='budgets']")).toHaveAttribute("data-tone", "danger");
  await expectReflow(page, "pilotage", testInfo);
  await audit(page, "pilotage", testInfo);
});

test("accueil public : formulaire de démonstration, reflow et accessibilité FR/EN", async ({ page }, testInfo) => {
  for (const locale of ["fr", "en"] as const) {
    await page.goto(`/${locale}#demo`);
    await expect(page.locator("#demo")).toBeVisible();
    await expectReflow(page, `demo-${locale}`, testInfo);
    await audit(page, `demo-${locale}`, testInfo);
  }
});
