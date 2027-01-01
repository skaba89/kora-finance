import { expect, test } from "@playwright/test";

import { createCompany, jour, postEntry, registerAndLogin } from "./helpers";

test("F05d : marge commerciale et BFR du pilotage après une vente et un achat", async ({ page }) => {
  await registerAndLogin(page);
  const companyId = await createCompany(page, "Négoce de Kipé SARL");
  await postEntry(page, companyId, {
    journal: "VT — Ventes",
    date: jour("02-10"),
    label: "Vente de marchandises",
    debit: "411",
    credit: "701",
    amount: "1000000",
  });
  await postEntry(page, companyId, {
    journal: "AC — Achats",
    date: jour("02-12"),
    label: "Achat de marchandises",
    debit: "601",
    credit: "401",
    amount: "600000",
  });

  await page.goto(`/dossiers/${companyId}`);
  // XA = 1 000 000 − 600 000 = 400 000, soit 40,0 % des ventes de marchandises.
  const marge = page.locator("[data-steering='marge']");
  await expect(marge).toHaveAttribute("data-tone", "ok");
  await expect(marge).toContainText("40,0 %");
  await expect(marge).toContainText(/Marge commerciale : 400\s000 GNF sur 1\s000\s000 GNF/);
  // BFR = actif circulant (client 1 000 000) − passif circulant (fournisseur 600 000).
  const bfr = page.locator("[data-steering='bfr']");
  await expect(bfr).toContainText(/400\s000 GNF/);
  await expect(bfr).toContainText("Besoin de financement du cycle");
  await marge.getByRole("link").click();
  await expect(page).toHaveURL(/etats-financiers/);
});
