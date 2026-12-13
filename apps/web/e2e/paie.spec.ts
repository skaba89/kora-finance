import { expect, type Page, test } from "@playwright/test";

import { createCompany, openCompanyMenu, registerAndLogin, uniqueEmail } from "./helpers";

const ADMIN_EMAIL = "admin@recette.kora.gn";
const ADMIN_PASSWORD = "Recette-Plateforme-2026!";

async function nav(page: Page) {
  await openCompanyMenu(page);
  return page.getByRole("navigation").filter({ has: page.getByRole("searchbox", { name: "Rechercher un module" }) });
}

/** P17 : module désactivé par défaut ; registre, lot simulé, élément variable, arrêt et annulation. */
test("paie simulée : activée par la plateforme, du salarié au lot arrêté puis annulé", async ({ page, browser }) => {
  test.slow();
  await registerAndLogin(page, uniqueEmail("paie"));
  // Nom commençant par « 0 » : en tête de la liste paginée de l'administration.
  const name = `0 Paie E2E ${Date.now().toString(36)} SARL`;
  const companyId = await createCompany(page, name);

  await expect((await nav(page)).getByRole("link", { name: "Paie (simulation)" })).toHaveCount(0);
  await page.goto(`/dossiers/${companyId}/paie`);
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
  const card = admin.locator("[data-slot=card]").filter({ has: admin.getByText("Paie (simulation)", { exact: true }) });
  await card.getByRole("button", { name: "Activer" }).click();
  await expect(card.getByText("Actif", { exact: true })).toBeVisible();
  await adminContext.close();

  // Registre : salarié puis contrat daté.
  await page.goto(`/dossiers/${companyId}/paie`);
  await expect(page.getByRole("heading", { level: 1, name: "Paie (simulation)" })).toBeVisible();
  await expect(page.getByRole("note")).toContainText("SIMULATION — document non réglementaire");
  await page.getByRole("textbox", { name: "Matricule" }).fill("E-001");
  await page.getByRole("textbox", { name: "Nom complet" }).fill("Mariama Bah");
  await page.getByLabel("Date d'entrée").fill("2026-03-16");
  await page.getByRole("button", { name: "Inscrire" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "E-001 — Mariama Bah" })).toBeVisible();
  await page.getByRole("textbox", { name: /Salaire de base mensuel/ }).fill("3 000 000");
  await page.getByRole("button", { name: "Enregistrer le contrat" }).click();
  // Par rôle : Next 16 garde la page précédente, masquée, dans le DOM.
  await expect(page.getByRole("status").getByText("Contrat enregistré.")).toBeVisible();

  // Lot de mars : entrée en cours de mois, salaire entier et avertissement.
  await page.goto(`/dossiers/${companyId}/paie`);
  await page.getByRole("combobox", { name: "Mois" }).selectOption("3");
  await page.getByRole("spinbutton", { name: "Année" }).fill("2026");
  await page.getByRole("button", { name: "Créer le lot" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Paie simulée — mars 2026" })).toBeVisible();
  await expect(page.getByRole("note")).toContainText("SIMULATION");
  await expect(page.locator("[data-ok=false]")).toHaveCount(0);
  const runUrl = page.url();

  await page.getByRole("link", { name: /E-001/ }).click();
  await expect(page.locator("[data-warning=ENTRY_DURING_MONTH]")).toBeVisible();
  await page.getByRole("combobox", { name: "Nature" }).selectOption("AVANCE");
  await page.getByRole("textbox", { name: /Montant/ }).fill("100 000");
  await page.getByRole("button", { name: "Ajouter l'élément" }).click();
  // 3 000 000 − 125 000 (CNSS) − 93 750 (RTS) − 100 000 (avance).
  await expect(page.getByText(/2\s681\s250/).filter({ visible: true }).first()).toBeVisible();
  const payslip = page.waitForEvent("download");
  await page.getByRole("link", { name: "Bulletin PDF" }).click();
  expect((await payslip).suggestedFilename()).toMatch(/^simulation-bulletin-paie-.*\.pdf$/);

  await page.goto(runUrl);
  const journal = page.waitForEvent("download");
  await page.getByRole("link", { name: "Journal de paie Excel" }).click();
  expect((await journal).suggestedFilename()).toMatch(/^simulation-journal-paie-.*\.xlsx$/);

  // Arrêt confirmé : plus aucune action de modification, annulation motivée seulement.
  const finalize = page.waitForEvent("dialog").then(dialog => dialog.accept());
  await page.getByRole("button", { name: "Arrêter le lot" }).click();
  await finalize;
  await expect(page.locator("[data-run-status=FINALIZED]")).toBeVisible();
  await expect(page.getByRole("button", { name: "Recalculer" })).toHaveCount(0);

  await page.getByRole("textbox", { name: "Motif d'annulation" }).fill("Essai de recette");
  const cancel = page.waitForEvent("dialog").then(dialog => dialog.accept());
  await page.getByRole("button", { name: "Annuler le lot" }).click();
  await cancel;
  await expect(page.locator("[data-run-status=CANCELLED]")).toBeVisible();
  await expect(page.getByText(/motif : Essai de recette/)).toBeVisible();

  // Aucune écriture comptable créée.
  await page.goto(`/dossiers/${companyId}/ecritures`);
  await expect(page.getByText("Aucune écriture pour ces critères.")).toBeVisible();
});
