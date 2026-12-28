import { expect, type Page, test } from "@playwright/test";

import { createCompany } from "./helpers";

/**
 * SEC-1 : recette E2E positive de l'administration plateforme des licences
 * (anti-régression de #207). L'administrateur, l'offre et les dossiers clients
 * à états déterministes sont fournis par le seed
 * `kora.scripts.seed_platform_recette`, exécuté par `make e2e` avant
 * Playwright. Les dossiers mutables existent en N exemplaires : chaque
 * spécification sonde du premier au dernier et prend le premier à l'état
 * attendu, ce qui reste correct après une relance ou une reprise en CI.
 *
 * La console d'administration est une recette ordinateur : le projet mobile
 * est hors périmètre pour ces spécifications.
 */

const ADMIN_EMAIL = "admin@recette.kora.gn";
const ADMIN_PASSWORD = "Recette-Plateforme-2026!";
const CONSULTATION = "A Recette Licences Consultation";
const SUSPENSION = "A Recette Licences Suspension";
const REACTIVATION = "A Recette Licences Réactivation";
const RENEWAL = "A Recette Licences Renouvellement";
const CONFLICT_SUSPENSION = "A Recette Licences Conflit Suspension";
const CONFLICT_RENEWAL = "A Recette Licences Conflit Renouvellement";
const ACTIVATION = "A Recette Licences Activation";
const SLOTS = 4;
const SUSPENSION_409 = "État de licence modifié ; actualisez avant de réessayer.";
const RENEWAL_409 = "Une période commerciale chevauche déjà ces dates.";

test.beforeEach(() => {
  test.skip(
    test.info().project.name !== "chromium",
    "Console d'administration plateforme : recette ordinateur uniquement.",
  );
});

async function loginAdmin(page: Page) {
  await page.goto("/connexion");
  await page.getByLabel("Adresse email").fill(ADMIN_EMAIL);
  await page.getByLabel("Mot de passe").fill(ADMIN_PASSWORD);
  await page.getByRole("button", { name: "Se connecter" }).click();
  await expect(page).toHaveURL(/\/dossiers$/);
}

/** Confirme nativement les boîtes de dialogue (suspension, réactivation, renouvellement). */
function acceptDialogs(page: Page) {
  page.on("dialog", (dialog) => {
    void dialog.accept();
  });
}

/** Date civile AAAA-MM-JJ, décalée de `days` jours à partir d'aujourd'hui (UTC). */
function isoDayOffset(days: number): string {
  const day = new Date();
  day.setUTCDate(day.getUTCDate() + days);
  return day.toISOString().slice(0, 10);
}

/** Attend qu'une condition d'écran devienne vraie (rendu différé des Server Components). */
async function waitForState(check: () => Promise<boolean>, timeoutMs = 4_000): Promise<boolean> {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if (await check()) return true;
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  return false;
}

const singlePeriodWithButton = (page: Page, button: string) =>
  waitForState(async () =>
    Boolean(
      (await page.getByText("Périodes affichées : 1 / 1").isVisible()) &&
        (await page.getByRole("button", { name: button, exact: true }).isVisible()),
    ),
  );

const singleSuspendedPeriod = (page: Page) =>
  waitForState(async () =>
    Boolean(
      (await page.getByText("Périodes affichées : 1 / 1").isVisible()) &&
        (await page.getByText("Suspension enregistrée").isVisible()) &&
        (await page.getByRole("button", { name: "Réactiver", exact: true }).isVisible()),
    ),
  );

/** Ouvre le premier dossier du préfixe dont l'écran est dans l'état attendu. */
async function openFirstMatching(
  page: Page,
  prefix: string,
  ready: (page: Page) => Promise<boolean>,
) {
  for (let slot = 1; slot <= SLOTS; slot++) {
    await page.goto("/administration/licences");
    const link = page.getByRole("link", { name: `${prefix} ${slot}` });
    if (!(await waitForState(() => link.isVisible()))) continue;
    await link.click();
    await expect(page.getByRole("heading", { level: 2, name: `${prefix} ${slot}` })).toBeVisible();
    if (await ready(page)) return;
  }
  throw new Error(
    `Aucun dossier « ${prefix} 1..${SLOTS} » à l'état attendu ; relancez le seed plateforme.`,
  );
}

/** Période d'essai active avec son bouton de conversion (délai élargi : premier rendu lent). */
const trialToActivate = (page: Page) =>
  waitForState(async () =>
    Boolean(
      (await page.getByText("Type : Essai").isVisible())
        && (await page.getByRole("button", { name: "Activer", exact: true }).isVisible()),
    ),
  8_000);

/**
 * Ouvre un dossier « Activation {n} » qui garde une période d'essai à convertir.
 * La conversion essai → payé est définitive : les vagues sont consommables. Le
 * seed garantit avant chaque exécution qu'AU MOINS UN dossier du préfixe garde
 * un essai — pas forcément le plus récent. Le test parcourt donc les vagues du
 * plus haut numéro au plus bas (tri numérique : la liste est alphabétique, « 10 »
 * avant « 2 ») et ÉCHOUE si aucune n'est disponible : un `test.skip` masquerait
 * une régression de l'activation ou du seed (faux vert). La liste est rendue en
 * Suspense : la collecte des liens est pollée jusqu'au premier lien visible.
 */
async function openActivationWithTrial(page: Page): Promise<void> {
  await page.goto("/administration/licences");
  const links = page.getByRole("link", { name: new RegExp(`^${ACTIVATION} \\d+$`) });
  let names: string[] = [];
  const rendu = await waitForState(async () => {
    // Nom accessible (raison sociale) : le texte du lien contient aussi l'échéance (D2-c).
    names = await links.evaluateAll((elements) =>
      elements.map((element) => element.getAttribute("aria-label") ?? ""));
    return names.length > 0;
  }, 8_000);
  if (!rendu) {
    throw new Error(`Aucun dossier « ${ACTIVATION} {n} » ; relancez le seed plateforme.`);
  }
  const numbers = [...new Set(names.map((name) => Number(name.trim().split(" ").pop())))]
    .filter(Number.isInteger)
    .sort((a, b) => b - a);
  for (const number of numbers) {
    await page.goto("/administration/licences");
    const link = page.getByRole("link", { name: `${ACTIVATION} ${number}`, exact: true });
    if (!(await waitForState(() => link.isVisible()))) continue;
    await link.click();
    await expect(page.getByRole("heading", { level: 2, name: `${ACTIVATION} ${number}` })).toBeVisible();
    if (await trialToActivate(page)) return;
  }
  throw new Error(
    `Aucune période d'essai à convertir parmi « ${ACTIVATION} ${numbers.join(", ")} » : `
      + "le seed plateforme doit en fournir une avant chaque exécution.",
  );
}

test("l'administrateur plateforme consulte les licences et filtre par état", async ({ page }) => {
  await loginAdmin(page);
  await expect(page.getByRole("link", { name: "Administration", exact: true })).toBeVisible();
  await page.goto("/administration");
  await expect(page.getByRole("heading", { name: "Administration Kora Finance" })).toBeVisible();
  await page.getByRole("link", { name: "Consulter les licences" }).click();
  await expect(page).toHaveURL(/administration\/licences/);
  await expect(page.getByRole("heading", { name: "Licences commerciales" })).toBeVisible();

  await page.getByRole("link", { name: CONSULTATION }).click();
  await expect(page.getByRole("heading", { level: 2, name: CONSULTATION })).toBeVisible();
  await expect(page.getByText("Périodes affichées : 3 / 3")).toBeVisible();

  await page.getByRole("combobox", { name: "État" }).selectOption({ label: "Active" });
  await page.getByRole("button", { name: "Consulter" }).click();
  await expect(page.getByText("Périodes affichées : 1 / 3")).toBeVisible();
  await expect(page.getByText("Aucune période pour cet état.")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Suspendre", exact: true })).toBeVisible();
});

test("suspension auditée puis réactivation d'une période active", async ({ page }) => {
  await loginAdmin(page);
  acceptDialogs(page);
  await openFirstMatching(page, SUSPENSION, (current) => singlePeriodWithButton(current, "Suspendre"));

  await page.getByLabel("Motif de l’intervention").fill("Impayé constaté — suspension temporaire recette.");
  await page.getByRole("button", { name: "Suspendre", exact: true }).click();
  await expect(page.getByText("Suspension enregistrée")).toBeVisible();
  await expect(page.getByRole("button", { name: "Réactiver", exact: true })).toBeVisible();

  await page.getByLabel("Motif de l’intervention").fill("Régularisation du paiement — réactivation recette.");
  await page.getByRole("button", { name: "Réactiver", exact: true }).click();
  await expect(page.getByRole("button", { name: "Suspendre", exact: true })).toBeVisible();
  await expect(page.getByText("Suspension enregistrée")).toHaveCount(0);
});

test("réactivation directe d'une période suspendue en base", async ({ page }) => {
  await loginAdmin(page);
  acceptDialogs(page);
  await openFirstMatching(page, REACTIVATION, singleSuspendedPeriod);

  await page.getByLabel("Motif de l’intervention").fill("Paiement régularisé — réactivation recette.");
  await page.getByRole("button", { name: "Réactiver", exact: true }).click();
  await expect(page.getByRole("button", { name: "Suspendre", exact: true })).toBeVisible();
  await expect(page.getByText("Suspension enregistrée")).toHaveCount(0);
});

test("renouvellement : période adjacente créée, période actuelle inchangée", async ({ page }) => {
  await loginAdmin(page);
  acceptDialogs(page);
  await openFirstMatching(page, RENEWAL, (current) => singlePeriodWithButton(current, "Renouveler"));

  await page.getByLabel("Nouvelle fin (exclusive)").fill(isoDayOffset(180));
  await page.getByLabel("Motif du renouvellement").fill("Prolongation validée par la direction commerciale.");
  await page.getByRole("button", { name: "Renouveler", exact: true }).click();

  await expect(page.getByText("Déjà renouvelée.")).toBeVisible();
  await expect(page.getByText("Périodes affichées : 2 / 2")).toBeVisible();
  await expect(page.getByRole("button", { name: "Renouveler", exact: true })).toBeVisible();
});

test("activation : conversion définitive d'une période d'essai en payante", async ({ page }) => {
  await loginAdmin(page);
  acceptDialogs(page);
  await openActivationWithTrial(page);

  await page.getByLabel("Motif de l’activation").fill("Paiement d'ouverture reçu — activation recette.");
  await page.getByRole("button", { name: "Activer", exact: true }).click();

  // La conversion est définitive : la période devient payante, le bouton
  // disparaît et la suspension reste disponible sur la période convertie.
  await expect(page.getByText("Type : Payante")).toBeVisible();
  await expect(page.getByText("Périodes affichées : 1 / 1")).toBeVisible();
  await expect(page.getByRole("button", { name: "Activer", exact: true })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Suspendre", exact: true })).toBeVisible();
});

test("suspension concurrente : l'onglet obsolète reçoit un 409 explicite", async ({ page }) => {
  await loginAdmin(page);
  acceptDialogs(page);
  await openFirstMatching(
    page, CONFLICT_SUSPENSION, (current) => singlePeriodWithButton(current, "Suspendre"),
  );

  const stale = await page.context().newPage();
  acceptDialogs(stale);
  await stale.goto(page.url());

  await page.getByLabel("Motif de l’intervention").fill("Incident de paiement signalé par le client.");
  await page.getByRole("button", { name: "Suspendre", exact: true }).click();
  await expect(page.getByText("Suspension enregistrée")).toBeVisible();

  await stale.getByLabel("Motif de l’intervention").fill("Tentative depuis un onglet devenu obsolète.");
  await stale.getByRole("button", { name: "Suspendre", exact: true }).click();
  // L'annonceur de routes Next.js a aussi le rôle alert : on vise l'alerte applicative.
  await expect(stale.locator('[data-slot="alert"]')).toContainText(SUSPENSION_409);
  await stale.close();
});

test("renouvellement concurrent : le second onglet reçoit un 409 de chevauchement", async ({ page }) => {
  await loginAdmin(page);
  acceptDialogs(page);
  await openFirstMatching(
    page, CONFLICT_RENEWAL, (current) => singlePeriodWithButton(current, "Renouveler"),
  );

  const stale = await page.context().newPage();
  acceptDialogs(stale);
  await stale.goto(page.url());

  await page.getByLabel("Nouvelle fin (exclusive)").fill(isoDayOffset(180));
  await page.getByLabel("Motif du renouvellement").fill("Renouvellement validé par le service commercial.");
  await page.getByRole("button", { name: "Renouveler", exact: true }).click();
  await expect(page.getByText("Déjà renouvelée.")).toBeVisible();

  await stale.getByLabel("Nouvelle fin (exclusive)").fill(isoDayOffset(180));
  await stale.getByLabel("Motif du renouvellement").fill("Soumission depuis un onglet devenu obsolète.");
  await stale.getByRole("button", { name: "Renouveler", exact: true }).click();
  // L'annonceur de routes Next.js a aussi le rôle alert : on vise l'alerte applicative.
  await expect(stale.locator('[data-slot="alert"]')).toContainText(RENEWAL_409);
  await stale.close();
});

test("C03 : publication d'une offre puis première attribution d'un essai", async ({ page }) => {
  await loginAdmin(page);
  acceptDialogs(page);
  const stamp = Date.now();
  const code = `e2e-c03-${stamp}`;
  // Dossier neuf, sans période : nom trié en tête de la première page de la console.
  const company = `A Recette Licences Attribution ${stamp}`;
  const companyId = await createCompany(page, company);

  await page.goto("/administration/licences");
  await page.getByText("Publier une version d’offre").click();
  await page.getByLabel("Code de l’offre").fill(code);
  await page.getByLabel("Comptabilité", { exact: true }).check();
  await page.getByLabel("Plafond de dossiers actifs").fill("5");
  await page.getByRole("button", { name: "Publier l’offre" }).click();
  await expect(page.getByText(`${code} v1 — dossiers : 5, collaborateurs : illimité — Comptabilité`)).toBeVisible();

  await page.getByRole("link", { name: company }).click();
  await expect(page.getByRole("heading", { level: 2, name: company })).toBeVisible();
  await expect(page.getByText("Aucune période de licence enregistrée.")).toBeVisible();
  await page.locator("#attribution-offre").selectOption(`1:${code}`);
  await page.locator("#attribution-fin").fill(isoDayOffset(30));
  await page.locator("#attribution-motif").fill("Essai demandé par le client");
  await page.getByRole("button", { name: "Attribuer", exact: true }).click();
  await expect(page.getByText("Périodes affichées : 1 / 1")).toBeVisible();
  await expect(page.getByText("Type : Essai")).toBeVisible();

  // Même période renvoyée : l'API refuse le chevauchement, rien n'est ajouté.
  await page.locator("#attribution-offre").selectOption(`1:${code}`);
  await page.locator("#attribution-fin").fill(isoDayOffset(30));
  await page.locator("#attribution-motif").fill("Essai demandé par le client");
  await page.getByRole("button", { name: "Attribuer", exact: true }).click();
  await expect(page.getByRole("alert").filter({ hasText: RENEWAL_409 })).toBeVisible();
  await expect(page.getByText("Périodes affichées : 1 / 1")).toBeVisible();

  // D2-c : l'essai de 30 jours figure sous « Expire bientôt », avec sa date de fin.
  await page.getByRole("link", { name: "Expire bientôt (30 jours)" }).click();
  const listed = page.getByRole("link", { name: company, exact: true });
  await expect(listed).toBeVisible();
  await expect(listed).toContainText("Fin :");
  await expect(listed).toContainText("Expire bientôt");

  // D2-b : le dossier affiche l'échéance de l'essai, masquable pour la journée.
  await page.goto(`/dossiers/${companyId}`);
  const banner = page.getByRole("note").filter({ hasText: "Période d'essai : il reste 30 jour(s)" });
  await expect(banner).toBeVisible();
  await banner.getByRole("button", { name: "Masquer pour aujourd'hui" }).click();
  await expect(banner).toHaveCount(0);
});

test("la console des licences est consultable en anglais", async ({ page }) => {
  await page.goto("/en/connexion");
  await page.getByLabel("Email address").fill(ADMIN_EMAIL);
  await page.getByLabel("Password").fill(ADMIN_PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/dossiers/);

  await page.goto("/en/administration/licences");
  await expect(page.getByRole("heading", { name: "Commercial licenses" })).toBeVisible();
  await page.getByRole("link", { name: CONSULTATION }).click();
  await expect(page.getByRole("heading", { level: 2, name: CONSULTATION })).toBeVisible();
  await expect(page.getByText("Displayed periods : 3 / 3")).toBeVisible();
  await expect(page.getByText("Kind : Paid")).toHaveCount(2);
  await expect(page.getByText("Kind : Trial")).toHaveCount(1);
});
