import { expect, test } from "@playwright/test";
import { ANNEE, createCompany, registerAndLogin } from "./helpers";

test("précontrôle d'import équilibré et anomalie sans création d'écriture", async ({ page }) => {
  test.setTimeout(90_000);
  await registerAndLogin(page);
  const companyId = await createCompany(page, "Import comptable Guinée");
  await page.goto(`/dossiers/${companyId}/ecritures`);
  await page.getByRole("link", { name: "Importer des écritures" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Importer des écritures");
  const header = "journal;ecriture;date;compte;libelle;debit;credit\n";
  const first = `VT;1;${ANNEE}-03-15;571;Vente;1500000;0\n`;
  const file = page.getByLabel("Fichier comptable (10 Mio maximum)");
  const submit = page.getByRole("button", { name: "Déposer et précontrôler" });
  await file.setInputFiles({ name: "desequilibre.csv", mimeType: "text/csv", buffer: Buffer.from(header + first) });
  await submit.click();
  await expect(page.getByRole("heading", { name: "Anomalies détectées — corrigez le fichier" })).toBeVisible();
  await expect(page.getByText("unbalanced_entry", { exact: true })).toBeVisible();
  await file.setInputFiles({ name: "equilibre.csv", mimeType: "text/csv", buffer: Buffer.from(header + first + `VT;1;${ANNEE}-03-15;701;Vente;0;1500000\n`) });
  await submit.click();
  await expect(page.getByRole("heading", { name: "Précontrôle réussi — aucune écriture créée" })).toBeVisible();
  await expect(page.getByText(/1\s500\s000 GNF/)).toHaveCount(2);
  await page.goto(`/dossiers/${companyId}/ecritures`);
  await expect(page.getByText("Aucune écriture pour ces critères.")).toBeVisible();
});

test("revue paginée du rapport conservé au-delà de 200 anomalies", async ({ page }) => {
  test.setTimeout(120_000);
  await registerAndLogin(page);
  const companyId = await createCompany(page, "Import volumineux Guinée");
  await page.goto(`/dossiers/${companyId}/ecritures/importer`);
  const header = "journal;ecriture;date;compte;libelle;debit;credit\n";
  const body = Array.from(
    { length: 210 },
    (_, i) => `VT;${i + 1};${ANNEE}-03-15;571;Vente;1000;0\n`,
  ).join("");
  const file = page.getByLabel("Fichier comptable (10 Mio maximum)");
  await file.setInputFiles({ name: "volume.csv", mimeType: "text/csv", buffer: Buffer.from(header + body) });
  const submit = page.getByRole("button", { name: "Déposer et précontrôler" });
  await submit.click();
  await expect(page.getByRole("heading", { name: "Anomalies détectées — corrigez le fichier" })).toBeVisible();
  await expect(page.getByText(/Seules les 200 premières anomalies/)).toBeVisible();
  await expect(page.getByRole("cell", { name: "200", exact: true })).toBeVisible();
  const more = page.getByRole("button", { name: /Afficher plus d.anomalies \(10\)/ });
  await more.click();
  await expect(page.getByRole("cell", { name: "211", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: /Afficher plus d.anomalies/ })).toHaveCount(0);
});

test("confirmation d'un import : brouillons créés dans le journal, jamais validés", async ({ page }) => {
  test.setTimeout(120_000);
  await registerAndLogin(page);
  const companyId = await createCompany(page, "Import confirmé Guinée");
  await page.goto(`/dossiers/${companyId}/ecritures/importer`);
  const header = "journal;ecriture;date;compte;libelle;debit;credit\n";
  const lignes =
    `VT;AC-2026-101;${ANNEE}-03-15;571;Vente comptant;1500000;0\n` +
    `VT;AC-2026-101;${ANNEE}-03-15;701;Vente comptant;0;1500000\n` +
    `VT;AC-2026-102;${ANNEE}-03-20;571;Vente crédit;3000000;0\n` +
    `VT;AC-2026-102;${ANNEE}-03-20;411;Vente crédit;0;3000000\n`;
  const file = page.getByLabel("Fichier comptable (10 Mio maximum)");
  const submit = page.getByRole("button", { name: "Déposer et précontrôler" });
  await file.setInputFiles({ name: "ventes.csv", mimeType: "text/csv", buffer: Buffer.from(header + lignes) });
  await submit.click();
  await expect(page.getByRole("heading", { name: "Précontrôle réussi — aucune écriture créée" })).toBeVisible();
  // Le bouton n'apparaît que pour un précontrôle vert ; rien n'est validé automatiquement.
  const confirmer = page.getByRole("button", { name: "Comptabiliser en brouillons" });
  await expect(confirmer).toBeVisible();
  await expect(page.getByText(/Aucune écriture n.est validée automatiquement/)).toBeVisible();
  await confirmer.click();
  await expect(page.getByRole("heading", { name: "Import comptabilisé en brouillons" })).toBeVisible();
  await expect(page.getByText(/Confirmé le/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Comptabiliser en brouillons" })).toHaveCount(0);
  // Les brouillons figurent dans le journal ; rien n'a été validé automatiquement.
  await page.getByRole("link", { name: "Voir les écritures" }).click();
  await expect(page.getByText("Vente comptant")).toHaveCount(1);
  await expect(page.getByText("Vente crédit")).toHaveCount(1);
  await page.goto(`/dossiers/${companyId}/ecritures?statut=DRAFT`);
  await expect(page.getByText("Vente comptant")).toHaveCount(1);
  await page.goto(`/dossiers/${companyId}/ecritures?statut=POSTED`);
  await expect(page.getByText("Aucune écriture pour ces critères.")).toBeVisible();
});

test("validation en masse d'un import confirmé, en tâche de fond (L2)", async ({ page }) => {
  test.setTimeout(120_000);
  await registerAndLogin(page);
  const companyId = await createCompany(page, "Import validé en masse Guinée");
  await page.goto(`/dossiers/${companyId}/ecritures/importer`);
  const header = "journal;ecriture;date;compte;libelle;debit;credit\n";
  // Fichier volontairement non trié : la numérotation suit les dates.
  const lignes =
    `VT;AC-2026-202;${ANNEE}-03-20;571;Vente crédit;3000000;0\n` +
    `VT;AC-2026-202;${ANNEE}-03-20;411;Vente crédit;0;3000000\n` +
    `VT;AC-2026-201;${ANNEE}-03-15;571;Vente comptant;1500000;0\n` +
    `VT;AC-2026-201;${ANNEE}-03-15;701;Vente comptant;0;1500000\n`;
  await page.getByLabel("Fichier comptable (10 Mio maximum)").setInputFiles({ name: "masse.csv", mimeType: "text/csv", buffer: Buffer.from(header + lignes) });
  await page.getByRole("button", { name: "Déposer et précontrôler" }).click();
  await expect(page.getByRole("heading", { name: "Précontrôle réussi — aucune écriture créée" })).toBeVisible({ timeout: 30_000 });
  await page.getByRole("button", { name: "Comptabiliser en brouillons" }).click();
  await expect(page.getByRole("heading", { name: "Import comptabilisé en brouillons" })).toBeVisible({ timeout: 30_000 });

  const postAll = page.getByRole("button", { name: "Valider toutes les écritures de l’import" });
  const accept = page.waitForEvent("dialog").then(dialog => dialog.accept());
  await postAll.click();
  await accept;
  await expect(page.getByRole("status").filter({ hasText: "Écritures validées et numérotées : 2" })).toBeVisible({ timeout: 30_000 });

  await page.goto(`/dossiers/${companyId}/ecritures?statut=DRAFT`);
  await expect(page.getByText("Aucune écriture pour ces critères.")).toBeVisible();
  await page.goto(`/dossiers/${companyId}/ecritures?statut=POSTED`);
  await expect(page.getByText("Vente comptant").filter({ visible: true })).toHaveCount(1);
  await expect(page.getByText("Vente crédit").filter({ visible: true })).toHaveCount(1);
});

test("annulation d'un batch confirmé : brouillons supprimés puis reprise du même fichier", async ({ page }) => {
  test.setTimeout(120_000);
  await registerAndLogin(page);
  const companyId = await createCompany(page, "Import annulé Guinée");
  await page.goto(`/dossiers/${companyId}/ecritures/importer`);
  const header = "journal;ecriture;date;compte;libelle;debit;credit\n";
  const lignes =
    `VT;AN-2026-201;${ANNEE}-03-15;571;Vente comptant;1500000;0\n` +
    `VT;AN-2026-201;${ANNEE}-03-15;701;Vente comptant;0;1500000\n`;
  const contenu = Buffer.from(header + lignes);
  const file = page.getByLabel("Fichier comptable (10 Mio maximum)");
  const submit = page.getByRole("button", { name: "Déposer et précontrôler" });
  await file.setInputFiles({ name: "ventes.csv", mimeType: "text/csv", buffer: contenu });
  await submit.click();
  await expect(page.getByRole("heading", { name: "Précontrôle réussi — aucune écriture créée" })).toBeVisible();
  await page.getByRole("button", { name: "Comptabiliser en brouillons" }).click();
  await expect(page.getByRole("heading", { name: "Import comptabilisé en brouillons" })).toBeVisible();
  // Annulation définitive du batch confirmé : les brouillons sont supprimés.
  await page.getByRole("button", { name: "Annuler ce dépôt" }).click();
  await expect(page.getByRole("heading", { name: "Dépôt annulé" })).toBeVisible();
  await expect(page.getByText(/Le même fichier corrigé peut être redéposé/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Annuler ce dépôt" })).toHaveCount(0);
  await page.goto(`/dossiers/${companyId}/ecritures`);
  await expect(page.getByText("Aucune écriture pour ces critères.")).toBeVisible();
  // Reprise immédiate : le même fichier repart sur un batch neuf, confirmable.
  await page.goto(`/dossiers/${companyId}/ecritures/importer`);
  await file.setInputFiles({ name: "ventes.csv", mimeType: "text/csv", buffer: contenu });
  await submit.click();
  await expect(page.getByRole("heading", { name: "Précontrôle réussi — aucune écriture créée" })).toBeVisible();
  await page.getByRole("button", { name: "Comptabiliser en brouillons" }).click();
  await expect(page.getByRole("heading", { name: "Import comptabilisé en brouillons" })).toBeVisible();
});
