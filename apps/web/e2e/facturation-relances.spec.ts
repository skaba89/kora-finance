import { expect, test } from "@playwright/test";

import { createCompany, registerAndLogin } from "./helpers";

/** P06-C : préparation manuelle de relance SaaS (copie / mailto, sans SMTP). */

const ADMIN_EMAIL = "admin@recette.kora.gn";
const ADMIN_PASSWORD = "Recette-Plateforme-2026!";

function isoDaysAgo(days: number): string {
  const d = new Date();
  d.setUTCDate(d.getUTCDate() - days);
  return d.toISOString().slice(0, 10);
}

test("facturation SaaS : préparer une relance sur facture échue", async ({ page, browser }) => {
  test.skip(test.info().project.name !== "chromium", "Console d'administration : recette ordinateur uniquement.");

  const company = `0 Relance SaaS E2E ${Date.now()}`;
  const owner = await browser.newPage();
  await registerAndLogin(owner);
  await createCompany(owner, company);
  await owner.close();

  await page.goto("/connexion");
  await page.getByLabel("Adresse email").fill(ADMIN_EMAIL);
  await page.getByLabel("Mot de passe").fill(ADMIN_PASSWORD);
  await page.getByRole("button", { name: "Se connecter" }).click();
  await expect(page).toHaveURL(/\/dossiers$/);

  await page.goto("/administration/facturation");
  await expect(page.getByRole("heading", { level: 1, name: "Facturation des abonnements" })).toBeVisible();

  await page.getByLabel("Dossier client").selectOption({ label: company });
  await page.getByLabel("Libellé").fill("Abonnement Kora Finance — Relance E2E");
  // L'échéance ne peut précéder l'émission : une facture échue a été émise avant.
  await page.getByLabel("Date d'émission").fill(isoDaysAgo(10));
  await page.getByLabel("Échéance").fill(isoDaysAgo(7));
  await page.getByLabel("Montant HT (GNF)").fill("100000");
  await page.getByLabel(/Taux de TVA/).fill("0");
  await page.getByRole("button", { name: "Émettre la facture" }).click();
  // Attendre l'émission avant de filtrer : naviguer trop tôt masquerait un refus.
  const issued = page.getByRole("list", { name: "Factures" }).getByRole("listitem").filter({ hasText: company });
  await expect(issued).toHaveCount(1);

  await page
    .getByRole("navigation", { name: "Filtrer par état" })
    .getByRole("link", { name: /Impayée échue/ })
    .click();
  const card = page.getByRole("list", { name: "Factures" }).getByRole("listitem").filter({ hasText: company });
  await expect(card).toHaveCount(1);
  await expect(card).toContainText("Impayée échue");
  await expect(card).toContainText(/100\s000\sGNF/);

  await card.getByRole("button", { name: "Préparer une relance" }).click();
  const dialog = page.getByRole("dialog", { name: "Préparer une relance" });
  await expect(dialog).toBeVisible();
  const textbox = dialog.getByRole("textbox", { name: "Texte de relance" });
  await expect(textbox).toHaveValue(new RegExp(company));
  await expect(textbox).toHaveValue(/100\s000\sGNF/);
  await expect(textbox).toHaveValue(/aucun email automatique/);
  await expect(dialog.getByRole("link", { name: "Ouvrir le client mail" })).toHaveAttribute(
    "href",
    /^mailto:\?subject=/,
  );
  await dialog.getByRole("button", { name: "Copier le texte" }).click();
  // En E2E (http://web:3000, contexte non sécurisé) le presse-papiers n'existe pas :
  // l'échec doit être annoncé et le texte sélectionné. La copie réussie est testée en Vitest.
  await expect(dialog.getByRole("alert")).toContainText("Copie automatique indisponible");
  await expect(textbox).toBeFocused();
});
