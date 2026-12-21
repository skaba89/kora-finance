import { randomUUID } from "node:crypto";

import { expect, type Page, test } from "@playwright/test";

import { createCompany, login, registerAndLogin } from "./helpers";

/**
 * P05-C : archivage d'un dossier par son dirigeant, puis abonnement de périmètre
 * géré par l'administration plateforme. Le compte administrateur et l'offre
 * « recette-quotas » (1 dossier) viennent de `kora.scripts.seed_platform_recette`.
 * La pile est en mode « observe » : un dépassement est signalé, jamais bloqué.
 */

const ADMIN_EMAIL = "admin@recette.kora.gn";
const ADMIN_PASSWORD = "Recette-Plateforme-2026!";

function acceptDialogs(page: Page) {
  page.on("dialog", (dialog) => void dialog.accept());
}

async function logout(page: Page) {
  await page.context().clearCookies();
}

test("un dossier archivé passe en lecture seule puis se réactive", async ({ page }) => {
  acceptDialogs(page);
  await registerAndLogin(page);
  const id = await createCompany(page, `Archivage ${randomUUID().slice(0, 8)}`);
  const settings = `/dossiers/${id}/parametres/entreprise`;

  await page.goto(settings);
  await expect(page.getByRole("button", { name: "Enregistrer" })).toBeVisible();
  await page.getByLabel("Motif").fill("Cessation d'activité");
  await page.getByRole("button", { name: "Archiver le dossier" }).click();
  await expect(page.getByRole("note").filter({ hasText: "Dossier archivé : lecture seule" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Enregistrer" })).toHaveCount(0);

  // La consultation reste possible, et le rappel suit l'utilisateur.
  await page.goto(`/dossiers/${id}/balance`);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.getByRole("note").filter({ hasText: "lecture seule" })).toBeVisible();
  await page.goto("/dossiers?liste=1");
  await expect(page.getByText("Archivé", { exact: true })).toBeVisible();

  await page.goto(settings);
  await page.getByLabel("Motif").fill("Reprise d'activité");
  await page.getByRole("button", { name: "Réactiver le dossier" }).click();
  await expect(page.getByRole("button", { name: "Enregistrer" })).toBeVisible();
  await expect(page.getByRole("note").filter({ hasText: "lecture seule" })).toHaveCount(0);
});

test("abonnement d'entreprise : rattachements, dépassement observé et vue client", async ({ page }) => {
  test.skip(
    test.info().project.name !== "chromium",
    "Console d'administration plateforme : recette ordinateur uniquement.",
  );
  acceptDialogs(page);
  const suffix = randomUUID().slice(0, 8);
  const [first, second] = [`Titulaire ${suffix}`, `Filiale ${suffix}`];
  const email = await registerAndLogin(page);
  const id = await createCompany(page, first);
  await createCompany(page, second);

  await page.goto("/administration/abonnements");
  await expect(page.getByRole("heading", { name: "Abonnements et quotas" })).toHaveCount(0);

  await logout(page);
  await page.goto("/connexion");
  await page.getByLabel("Adresse email").fill(ADMIN_EMAIL);
  await page.getByLabel("Mot de passe").fill(ADMIN_PASSWORD);
  await page.getByRole("button", { name: "Se connecter" }).click();
  await expect(page).toHaveURL(/\/dossiers$/);
  await page.goto("/administration");
  await page.getByRole("link", { name: "Gérer les abonnements" }).click();
  await page.getByLabel("Nom du titulaire").fill(first);
  await page.getByRole("button", { name: "Rechercher" }).click();
  await page.getByRole("combobox", { name: "Titulaire", exact: true }).selectOption({ label: first });
  const offer = page.getByRole("combobox", { name: "Offre" });
  await offer.selectOption((await offer.locator("option", { hasText: "recette-quotas v1" }).getAttribute("value"))!);
  const today = new Date();
  const day = (offset: number) =>
    new Date(today.getTime() + offset * 86_400_000).toISOString().slice(0, 10);
  await page.getByLabel("Début").fill(day(-1));
  await page.getByLabel("Fin (exclue)").fill(day(60));
  await page.getByLabel("Motif").fill("Contrat signé");
  await page.getByRole("button", { name: "Ouvrir l’abonnement" }).click();
  await expect(page.getByRole("heading", { level: 1, name: first })).toBeVisible();

  for (const name of [first, second]) {
    await page.getByLabel("Filtrer par nom").fill(name);
    await page.getByRole("button", { name: "Filtrer", exact: true }).click();
    await page.getByRole("combobox", { name: "Dossier", exact: true }).selectOption({ label: name });
    await page.locator("#motif-rattacher").fill("Rattachement convenu");
    await page.getByRole("button", { name: "Rattacher", exact: true }).click();
    await expect(page.getByRole("listitem", { name })).toBeVisible();
  }
  await expect(page.getByRole("alert").filter({ hasText: "2 dossiers actifs pour un plafond de 1" })).toBeVisible();
  await expect(page.getByText("Dépassement observé (non bloqué)")).toBeVisible();

  await logout(page);
  await login(page, email);
  await expect(page).toHaveURL(/\/dossiers$/);
  await page.goto(`/dossiers/${id}/parametres/abonnement`);
  const usage = page.getByRole("group", { name: "Dossiers actifs" });
  await expect(usage.getByText("2 / 1")).toBeVisible();
  await expect(usage.getByText(/Plafond dépassé/)).toBeVisible();
});
