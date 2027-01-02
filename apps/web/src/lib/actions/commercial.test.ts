import { afterEach, describe, expect, it, vi } from "vitest";

import { fr } from "@/lib/i18n/fr";
import { form, IDLE, nextHeadersMock, stubApi } from "@/test/server-actions";

vi.mock("next/headers", () => nextHeadersMock());
vi.mock("next/cache", () => ({ refresh: vi.fn(), revalidatePath: vi.fn() }));
vi.mock("next/navigation", () => ({
  redirect: (url: string) => {
    throw new Error(`redirection:${url}`);
  },
}));

const commercial = await import("./commercial");
const scopes = "/api/v1/platform/commercial-scopes";
const HOLDER = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";
const REFUS = { status: 409, body: { detail: "Quota dépassé.", code: "quota" } };

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("archivage d'un dossier (P05-C)", () => {
  it("archivage et réactivation avec motif", async () => {
    const sent = stubApi();
    expect(await commercial.switchArchiveAction("c1", "archive", IDLE, form({ reason: "Cessation" }))).toEqual({
      status: "success",
      message: fr.archive.archived,
    });
    expect(await commercial.switchArchiveAction("c1", "reactivation", IDLE, form({ reason: "Reprise" }))).toEqual({
      status: "success",
      message: fr.archive.reactivated,
    });
    expect(sent.map((r) => [r.path, r.body])).toEqual([
      ["/api/v1/companies/c1/archive", { reason: "Cessation" }],
      ["/api/v1/companies/c1/reactivation", { reason: "Reprise" }],
    ]);
  });

  it("refus de l'API rendu", async () => {
    stubApi(() => REFUS);
    expect(await commercial.switchArchiveAction("c1", "archive", IDLE, form({}))).toMatchObject({ status: "error", message: "Quota dépassé." });
  });
});

describe("périmètres commerciaux (plateforme)", () => {
  it("ouverture : titulaire et offre exigés, puis page du périmètre", async () => {
    const sent = stubApi(() => ({ status: 201, body: { id: "s1" } }));
    expect(await commercial.openScopeAction("company", IDLE, form({ offer: "PME", holder_id: HOLDER }))).toEqual({
      status: "error",
      message: "Choisissez un titulaire et une offre.",
    });
    expect(sent).toEqual([]);
    const values = form({ offer: "2:PME", holder_id: HOLDER, starts_on: "2027-01-01", ends_on: "2027-12-31", reason: "Contrat" });
    await expect(commercial.openScopeAction("company", IDLE, values)).rejects.toThrow("redirection:/administration/abonnements/s1");
    expect(sent[0]).toEqual({
      method: "POST",
      path: scopes,
      body: { kind: "company", holder_id: HOLDER, offer_code: "PME", offer_version: 2, starts_on: "2027-01-01", ends_on: "2027-12-31", reason: "Contrat" },
    });
  });

  it("ouverture refusée par l'API", async () => {
    stubApi(() => REFUS);
    expect(await commercial.openScopeAction("firm", IDLE, form({ offer: "1:CAB", holder_id: HOLDER }))).toMatchObject({ status: "error" });
  });

  it("changement d'offre avec l'offre attendue (verrou optimiste)", async () => {
    const sent = stubApi();
    expect(await commercial.changeScopeOfferAction("s1", { code: "PME", version: 1 }, IDLE, form({ offer: "" }))).toEqual({
      status: "error",
      message: "Choisissez une offre.",
    });
    expect(await commercial.changeScopeOfferAction("s1", { code: "PME", version: 1 }, IDLE, form({ offer: "3:PRO", reason: "Croissance" }))).toEqual({
      status: "success",
      message: fr.common.saved,
    });
    expect(sent[0]).toEqual({
      method: "PUT",
      path: `${scopes}/s1/offer`,
      body: { offer_code: "PRO", offer_version: 3, expected_offer_code: "PME", expected_offer_version: 1, reason: "Croissance" },
    });
  });

  it("échéance, clôture, rattachement et détachement transmis", async () => {
    const sent = stubApi();
    const reason = form({ reason: "Motif", ends_on: "2027-06-30", company_id: HOLDER });
    for (const result of [
      await commercial.changeScopeEndDateAction("s1", IDLE, reason),
      await commercial.closeScopeAction("s1", IDLE, reason),
      await commercial.attachDossierAction("s1", IDLE, reason),
      await commercial.detachDossierAction("s1", "d1", IDLE, reason),
    ]) {
      expect(result).toEqual({ status: "success", message: fr.common.saved });
    }
    expect(sent.map((r) => [r.method, r.path])).toEqual([
      ["PUT", `${scopes}/s1/end-date`],
      ["POST", `${scopes}/s1/closure`],
      ["POST", `${scopes}/s1/dossiers`],
      ["POST", `${scopes}/s1/dossiers/d1/detachment`],
    ]);
    expect(sent[2]?.body).toEqual({ company_id: HOLDER, reason: "Motif" });
  });

  it("rattachement : dossier exigé ; refus de l'API pour chaque action", async () => {
    const sent = stubApi(() => REFUS);
    expect(await commercial.attachDossierAction("s1", IDLE, form({ company_id: "x" }))).toEqual({ status: "error", message: "Choisissez un dossier." });
    expect(sent).toEqual([]);
    const reason = form({ reason: "Motif", company_id: HOLDER, offer: "1:PME" });
    for (const result of [
      await commercial.changeScopeOfferAction("s1", { code: "PME", version: 1 }, IDLE, reason),
      await commercial.changeScopeEndDateAction("s1", IDLE, reason),
      await commercial.closeScopeAction("s1", IDLE, reason),
      await commercial.attachDossierAction("s1", IDLE, reason),
      await commercial.detachDossierAction("s1", "d1", IDLE, reason),
    ]) {
      expect(result).toMatchObject({ status: "error", message: "Quota dépassé." });
    }
  });
});
