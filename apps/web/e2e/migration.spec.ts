import { expect, test } from "@playwright/test";
import { createCompany, registerAndLogin } from "./helpers";

// L'exercice ouvert à la création d'un dossier est celui de l'année en cours.
const YEAR = new Date().getFullYear();

/** Export aux colonnes non normalisées : titre, accents ANSI, montants avec espaces. */
const EXPORT = Buffer.from(
  [
    "Journal des ventes;;;;;;",
    "",
    "Code jnl;N° pièce;Date pièce;N° compte;Libellé;Débit;Crédit",
    `VTE;F-1;15/03/${YEAR};57100000;Encaissement comptoir;1 180 000,00;`,
    `VTE;F-1;15/03/${YEAR};701;Riz local;;1 180 000,00`,
    `VTE;F-2;20/03/${YEAR};41100000;Facture Diallo;500 000,00;`,
    `VTE;F-2;20/03/${YEAR};701;Facture Diallo;;500 000,00`,
    "",
  ].join("\r\n"),
  "latin1",
);

test("migration d'un export quelconque : colonnes, comptes, simulation, brouillons", async ({ page }) => {
  test.setTimeout(180_000);
  await registerAndLogin(page);
  const companyId = await createCompany(page, "Migration Guinée");
  await page.goto(`/dossiers/${companyId}/ecritures/importer`);
  await page.getByRole("link", { name: "Export CSV/Excel d’un autre logiciel" }).click();

  await page.getByLabel("Fichier exporté (10 Mio maximum)").setInputFiles({ name: "ventes.csv", mimeType: "text/csv", buffer: EXPORT });
  await page.getByRole("button", { name: "Déposer et lire le fichier" }).click();

  await expect(page.getByRole("heading", { name: "2. Colonnes" })).toBeFocused();
  await expect(page.getByLabel("Ligne des en-têtes")).toHaveValue("3");
  await expect(page.getByLabel("Encodage")).toHaveValue("cp1252");
  await expect(page.getByLabel("Format des dates")).toHaveValue("DD/MM/YYYY");
  await expect(page.getByLabel("Séparateur de milliers")).toHaveValue("space");
  await page.getByRole("button", { name: "Continuer" }).click();

  await expect(page.getByRole("heading", { name: "3. Comptes et journaux" })).toBeFocused();
  await expect(page.getByText("3 valeurs à associer")).toBeVisible();
  // Simuler trop tôt : les anomalies sont nommées, rien n'est importable.
  await page.getByRole("button", { name: "Lancer la simulation" }).click();
  await expect(page.getByText("Des anomalies empêchent l’import")).toBeVisible();
  await expect(page.getByText("Compte à associer")).toBeVisible();
  await expect(page.getByRole("button", { name: "Préparer l’import" })).toHaveCount(0);
  await page.getByRole("button", { name: "Revenir à l’étape 3 : Comptes et journaux" }).click();

  await page.getByRole("combobox", { name: "Correspondance de VTE" }).selectOption("VT");
  await page.getByRole("button", { name: "Accepter les 2 suggestions" }).click();
  await expect(page.getByText("Toutes les valeurs sont associées.")).toBeVisible();
  await page.getByRole("button", { name: "Lancer la simulation" }).click();

  await expect(page.getByText("Simulation sans anomalie — aucune écriture créée")).toBeVisible();
  await expect(page.getByRole("region", { name: "Rapprochement des totaux" }).getByText(/1\s680\s000 GNF/)).toHaveCount(4);
  await page.getByLabel("Nom du profil").fill("Ancien logiciel");
  await page.getByRole("button", { name: "Enregistrer un nouveau profil" }).click();
  await expect(page.getByText("Profil enregistré (version 1).")).toBeVisible();

  await page.getByRole("button", { name: "Préparer l’import" }).click();
  await expect(page.getByText("Import préparé et précontrôlé")).toBeVisible();
  await page.getByRole("button", { name: "Comptabiliser en brouillons" }).click();
  await expect(page.getByRole("heading", { name: "Import comptabilisé en brouillons" })).toBeVisible();

  await page.goto(`/dossiers/${companyId}/ecritures?statut=DRAFT`);
  await expect(page.getByText("Encaissement comptoir")).toHaveCount(1);
  await page.goto(`/dossiers/${companyId}/ecritures?statut=POSTED`);
  await expect(page.getByText("Aucune écriture pour ces critères.")).toBeVisible();

  // La trace et le profil sont conservés ; le même fichier est reconnu.
  await page.goto(`/dossiers/${companyId}/ecritures/importer?mode=assistant`);
  await expect(page.getByText("Un journal d’écritures — Confirmée en brouillons")).toBeVisible();
  await page.getByLabel("Fichier exporté (10 Mio maximum)").setInputFiles({ name: "ventes.csv", mimeType: "text/csv", buffer: EXPORT });
  await page.getByRole("button", { name: "Déposer et lire le fichier" }).click();
  await page.getByLabel("Profil enregistré").selectOption({ label: "Ancien logiciel" });
  await page.getByRole("button", { name: "Continuer" }).click();
  await expect(page.getByText("Toutes les valeurs sont associées.")).toBeVisible();
  await page.getByRole("button", { name: "Lancer la simulation" }).click();
  await expect(page.getByText(/Ce fichier a déjà été importé le/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Préparer l’import" })).toBeDisabled();
});

test("balance d'ouverture : refus du déséquilibre puis un seul brouillon d'à-nouveaux", async ({ page }) => {
  test.setTimeout(180_000);
  await registerAndLogin(page);
  const companyId = await createCompany(page, "Ouverture Guinée");
  await page.goto(`/dossiers/${companyId}/ecritures/importer?mode=assistant`);
  const balance = (caisse: string) =>
    Buffer.from(`Compte;Intitulé;Solde débiteur;Solde créditeur\n101;Capital;;1000000\n571;Caisse;${caisse};\n`);
  const envoyer = async (caisse: string) => {
    await page.getByRole("radio", { name: "Une balance d’ouverture" }).check();
    await page.getByLabel("Fichier exporté (10 Mio maximum)").setInputFiles({ name: "balance.csv", mimeType: "text/csv", buffer: balance(caisse) });
    await page.getByRole("button", { name: "Déposer et lire le fichier" }).click();
    await page.getByRole("button", { name: "Continuer" }).click();
    await page.getByRole("button", { name: "Lancer la simulation" }).click();
  };
  await envoyer("999000");
  await expect(page.getByText(/Écart entre débit et crédit : -1\s000 GNF/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Préparer l’import" })).toHaveCount(0);

  await page.getByRole("button", { name: "Revenir à l’étape 1 : Fichier" }).click();
  await envoyer("1000000");
  await page.getByRole("button", { name: "Préparer l’import" }).click();
  await page.getByRole("button", { name: "Comptabiliser en brouillons" }).click();
  await expect(page.getByRole("heading", { name: "Import comptabilisé en brouillons" })).toBeVisible();
  await page.goto(`/dossiers/${companyId}/ecritures?statut=DRAFT`);
  await expect(page.getByText("Balance d’ouverture")).toHaveCount(1);
});
