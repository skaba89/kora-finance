import { expect, test } from "@playwright/test";

import { createCompany, jour, registerAndLogin } from "./helpers";

test("catégorisation : le compte déjà choisi pour un libellé proche est proposé, jamais appliqué seul (L5b)", async ({
  page,
}) => {
  test.setTimeout(120_000);
  await registerAndLogin(page);
  const companyId = await createCompany(page, "Catégorisation Conakry");
  await page.goto(`/dossiers/${companyId}/tresorerie`);
  await expect(page.getByRole("heading", { name: "Trésorerie" })).toBeVisible();

  const accountForm = page.locator("form").filter({ has: page.getByLabel("Nom du compte") });
  await accountForm.getByLabel("Nom du compte").fill("BCRG principal");
  await accountForm.getByLabel("Type de mouvement").selectOption({ label: "Banque" });
  await accountForm.getByLabel("Compte comptable lié").selectOption({ label: "521 — Banques locales" });
  await accountForm.getByRole("button", { name: "Créer" }).click();
  await expect(page.getByRole("link", { name: "BCRG principal" })).toHaveAttribute("aria-current", "page");

  const form = page.locator("form").filter({ has: page.getByRole("button", { name: "Mouvement", exact: true }) });
  const counterpart = form.getByLabel("Compte de contrepartie");
  const suggestions = form.getByRole("region", { name: "Comptes déjà utilisés pour un libellé proche" });

  // Premier loyer : le compte est choisi à la main, aucun historique à proposer.
  await form.getByLabel("Type de mouvement").selectOption({ label: "Retrait" });
  await form.getByLabel("Montant (GNF)", { exact: true }).fill("3000000");
  await form.getByLabel("Date", { exact: true }).fill(jour("01-05"));
  await form.getByLabel("Libellé", { exact: true }).fill("Loyer bureau janvier");
  await counterpart.selectOption({ label: "622 — Locations et charges locatives" });
  await expect(suggestions).toHaveCount(0);
  await form.getByRole("button", { name: "Mouvement", exact: true }).click();
  await expect(
    page.getByRole("table", { name: "Mouvements", exact: true }).getByText("Loyer bureau janvier", { exact: true }).filter({ visible: true }),
  ).toBeVisible();

  // Deuxième loyer : la proposition apparaît, expliquée, sans toucher à la liste.
  await form.getByLabel("Type de mouvement").selectOption({ label: "Retrait" });
  await form.getByLabel("Montant (GNF)", { exact: true }).fill("3000000");
  await form.getByLabel("Date", { exact: true }).fill(jour("02-05"));
  const before = await counterpart.inputValue();
  await form.getByLabel("Libellé", { exact: true }).fill("Loyer bureau février");
  await expect(suggestions).toBeVisible();
  await expect(suggestions).toContainText("622 Locations et charges locatives");
  await expect(suggestions).toContainText(/1 mouvement\(s\) semblable\(s\) · ex\. « Loyer bureau janvier »/);
  await expect(suggestions).toContainText("sans intelligence artificielle générative");
  expect(await counterpart.inputValue()).toBe(before);

  await suggestions.getByRole("button", { name: "Utiliser 622 Locations et charges locatives" }).click();
  await expect(counterpart.locator("option:checked")).toHaveText("622 — Locations et charges locatives");
  await expect(form.getByText("Compte 622 — Locations et charges locatives sélectionné")).toBeVisible();
  await form.getByRole("button", { name: "Mouvement", exact: true }).click();

  const row = page
    .getByRole("table", { name: "Mouvements", exact: true })
    .getByRole("row")
    .filter({ hasText: "Loyer bureau février" });
  await expect(row).toContainText("622");
  // Formulaire réinitialisé : les propositions disparaissent.
  await expect(suggestions).toHaveCount(0);
});
