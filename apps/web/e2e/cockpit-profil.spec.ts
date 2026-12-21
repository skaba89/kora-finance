import { expect, test } from "@playwright/test";

import { createCompany, registerAndLogin, uniqueEmail } from "./helpers";

test("cockpit P10-B : le lecteur voit la vue lecture seule sans saisie", async ({ page, browser, baseURL }) => {
  const readerContext = await browser.newContext({ baseURL });
  try {
    const reader = await readerContext.newPage();
    const email = await registerAndLogin(reader, uniqueEmail("lecteur-cockpit"), "Lecteur Cockpit");
    await registerAndLogin(page);
    const id = await createCompany(page, "Dossier cockpit lecteur");

    await page.goto(`/dossiers/${id}/parametres/utilisateurs`);
    const add = page.locator("form").filter({ has: page.getByRole("button", { name: "Ajouter", exact: true }) });
    await add.getByLabel("Email").fill(email);
    await add.getByRole("combobox").selectOption("PME_LECTEUR");
    await add.getByRole("button", { name: "Ajouter" }).click();
    await expect(page.getByRole("cell", { name: /Lecteur Cockpit/ })).toBeVisible();

    // Le dirigeant conserve le cockpit dirigeant avec actions de saisie.
    await page.goto(`/dossiers/${id}`);
    await expect(page.locator("[data-cockpit-profile='dirigeant']")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Que voulez-vous enregistrer ?" })).toBeVisible();
    await expect(page.locator("[data-cockpit-block='priorities']")).toBeVisible();

    await reader.goto(`/dossiers/${id}`);
    await expect(reader.locator("[data-cockpit-profile='lecteur']")).toBeVisible();
    await expect(reader.getByText("Cockpit lecture seule")).toBeVisible();
    await expect(reader.getByRole("heading", { name: "Que voulez-vous enregistrer ?" })).toHaveCount(0);
    await expect(reader.locator("[data-cockpit-block='priorities']")).toHaveCount(0);
    await expect(reader.locator("[data-cockpit-block='quickActions']")).toHaveCount(0);
    const financialNav = reader.getByRole("region", { name: "Accès financiers" });
    await expect(financialNav).toBeVisible();
    // Le lien existe aussi dans la navigation latérale : rester dans le bloc cockpit.
    await expect(financialNav.getByRole("link", { name: "États financiers" })).toBeVisible();

    // Écrans réservés ouverts par leur adresse : « introuvable », jamais l'écran d'erreur
    // (le lecteur n'a ni audit:read ni members:read ; l'API répondrait 403).
    for (const path of ["journal-audit", "parametres/utilisateurs"]) {
      await reader.goto(`/dossiers/${id}/${path}`);
      await expect(reader.getByRole("heading", { name: "Page introuvable" })).toBeVisible();
      await expect(reader.getByText("Une erreur est survenue")).toHaveCount(0);
    }
  } finally {
    await readerContext.close();
  }
});
