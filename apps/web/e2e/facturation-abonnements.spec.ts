import { expect, test } from "@playwright/test";

import { createCompany, registerAndLogin } from "./helpers";

/** C02-A : facture d'abonnement, paiement saisi et reçu, par l'administration plateforme. */

const ADMIN_EMAIL = "admin@recette.kora.gn";
const ADMIN_PASSWORD = "Recette-Plateforme-2026!";

test("facturation des abonnements : émission, paiement partiel, reçu et refus hors plateforme", async ({ page, browser }) => {
  test.skip(test.info().project.name !== "chromium", "Console d'administration : recette ordinateur uniquement.");
  // Nom triant en tête de l'annuaire plateforme (liste de 200 dossiers).
  const company = `0 Facturation E2E ${Date.now()}`;

  const owner = await browser.newPage();
  await registerAndLogin(owner);
  await createCompany(owner, company);
  // Le dirigeant du dossier facturé n'accède pas à la facturation plateforme.
  await owner.goto("/administration/facturation");
  await expect(owner.getByRole("heading", { name: "Page introuvable" })).toBeVisible();
  await owner.close();

  await page.goto("/connexion");
  await page.getByLabel("Adresse email").fill(ADMIN_EMAIL);
  await page.getByLabel("Mot de passe").fill(ADMIN_PASSWORD);
  await page.getByRole("button", { name: "Se connecter" }).click();
  await expect(page).toHaveURL(/\/dossiers$/);
  await page.goto("/administration/facturation");
  await expect(page.getByRole("heading", { level: 1, name: "Facturation des abonnements" })).toBeVisible();
  await expect(page.getByText("MRR facturé (HT)")).toBeVisible();

  await page.getByLabel("Dossier client").selectOption({ label: company });
  await page.getByLabel("Libellé").fill("Abonnement Kora Finance — Essentiel");
  await page.getByLabel("Montant HT (GNF)").fill("350000");
  await page.getByLabel(/Taux de TVA/).fill("18");
  await page.getByRole("button", { name: "Émettre la facture" }).click();

  // Fiche de la facture dans la liste (le sélecteur du formulaire contient aussi le nom).
  const card = page.getByRole("list", { name: "Factures" }).getByRole("listitem").filter({ hasText: company });
  await expect(card).toHaveCount(1);
  await expect(card).toContainText(/413\s000\sGNF/);
  await expect(card).toContainText("Émise");
  await expect(card.getByRole("link", { name: "Facture PDF" })).toHaveAttribute(
    "href",
    /\/administration\/facturation\/factures\/[0-9a-f-]{36}\/pdf$/,
  );

  await card.getByText("Saisir un paiement reçu").click();
  await card.getByLabel("Montant (GNF)").fill("13000");
  await card.getByLabel("Mode").selectOption("MOBILE_MONEY");
  await card.getByLabel(/Référence/).fill("OM-E2E-0001");
  await card.getByRole("button", { name: "Enregistrer le paiement" }).click();

  await expect(card).toContainText("Partiellement payée");
  await expect(card).toContainText(/400\s000\sGNF/);
  await expect(card.getByText(/RC-\d{4}-\d{6}/)).toBeVisible();
  const receipt = card.getByRole("link", { name: "Reçu PDF" });
  const href = await receipt.getAttribute("href");
  expect(href).toMatch(/\/administration\/facturation\/recus\/[0-9a-f-]{36}\/pdf$/);
  const pdf = await page.request.get(href as string);
  expect(pdf.status()).toBe(200);
  expect(pdf.headers()["content-type"]).toContain("application/pdf");
});
