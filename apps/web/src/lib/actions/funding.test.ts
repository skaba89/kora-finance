import { afterEach, describe, expect, it, vi } from "vitest";

import { form, IDLE, nextHeadersMock, sentHeaders, stubApi } from "@/test/server-actions";

vi.mock("next/headers", () => nextHeadersMock());
vi.mock("next/cache", () => ({ refresh: vi.fn(), revalidatePath: vi.fn() }));

const funding = await import("./funding");
const base = "/api/v1/companies/c1/funding";
// Jeton factice construit à l'exécution (aucune valeur ressemblant à un secret dans le dépôt).
const TOKEN = "jeton-".repeat(5);

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("dossier de financement (phase 6)", () => {
  it.each([[{}], [{ fiscal_year_id: "y1", date_to: "31/12/2027" }]])("paquet : exercice et date valides exigés (%j)", async (values) => {
    const sent = stubApi();
    expect(await funding.createFundingPackAction("c1", false, IDLE, form(values))).toEqual({
      status: "error",
      message: "Sélectionnez un exercice et une date valide.",
    });
    expect(await funding.createFundingPackAction("c1", true, IDLE, form(values))).toEqual({
      status: "error",
      message: "Select a fiscal year and a valid date.",
    });
    expect(sent).toEqual([]);
  });

  it("paquet figé : date facultative transmise à null", async () => {
    const sent = stubApi(() => ({ status: 201, body: {} }));
    expect(await funding.createFundingPackAction("c1", false, IDLE, form({ fiscal_year_id: "y1" }))).toEqual({
      status: "success",
      message: "Dossier de financement généré et figé.",
    });
    expect(sent[0]).toEqual({ method: "POST", path: `${base}/packs`, body: { fiscal_year_id: "y1", date_to: null } });
  });

  it("quota d'exports atteint : refus de l'API rendu", async () => {
    stubApi(() => ({ status: 429, body: { detail: "Quota d'exports atteint.", code: "rate_limited" } }));
    expect(await funding.createFundingPackAction("c1", false, IDLE, form({ fiscal_year_id: "y1" }))).toMatchObject({
      status: "error",
      message: "Quota d'exports atteint.",
    });
  });

  it.each([
    [{ recipient: "", expires_in_days: "30" }],
    [{ recipient: "Banque", expires_in_days: "0" }],
    [{ recipient: "Banque", expires_in_days: "91" }],
    [{ recipient: "Banque", expires_in_days: "1e1" }],
    [{ recipient: "B".repeat(201), expires_in_days: "30" }],
  ])("lien : destinataire et durée de 1 à 90 jours exigés (%j)", async (values) => {
    const sent = stubApi();
    expect(await funding.createFundingLinkAction("c1", "k1", false, IDLE, form(values))).toEqual({
      status: "error",
      message: "Indiquez le destinataire et une durée entre 1 et 90 jours.",
    });
    expect(sent).toEqual([]);
  });

  it("lien créé : jeton rendu une seule fois à l'écran", async () => {
    const link = { token: TOKEN, recipient: "Banque Sahel", expires_at: "2027-04-30T00:00:00Z", id: "l1" };
    const sent = stubApi(() => ({ status: 201, body: link }));
    expect(
      await funding.createFundingLinkAction("c1", "k1", false, IDLE, form({ recipient: "Banque Sahel", expires_in_days: "30" })),
    ).toEqual({
      status: "success",
      message: "Lien créé. Copiez-le maintenant : il ne sera plus affiché.",
      data: { token: TOKEN, recipient: "Banque Sahel", expires_at: "2027-04-30T00:00:00Z" },
    });
    expect(sent[0]).toEqual({
      method: "POST",
      path: `${base}/packs/k1/links`,
      body: { recipient: "Banque Sahel", expires_in_days: 30 },
    });
  });

  it("révocation définitive du lien", async () => {
    const sent = stubApi(() => ({ status: 204 }));
    expect(await funding.revokeFundingLinkAction("c1", "l1", true, IDLE, new FormData())).toEqual({
      status: "success",
      message: "Link revoked.",
    });
    expect(sent[0]).toMatchObject({ method: "POST", path: `${base}/links/l1/revoke` });
  });
});

describe("consultation par le destinataire, sans compte", () => {
  it.each(["", "court", "avec espace dans le jeton 12345", "a".repeat(201)])("jeton mal formé %j : refus sans appel", async (token) => {
    const sent = stubApi();
    expect(await funding.consultFundingShareAction(token, false)).toEqual({
      ok: false,
      message: "Ce lien de consultation est invalide, expiré ou révoqué.",
    });
    expect(sent).toEqual([]);
  });

  it("jeton transmis dans le corps, jamais dans l'adresse ; aucun jeton de session envoyé", async () => {
    const pack = { company_name: "Atelier", documents: [] };
    const sent = stubApi(() => ({ status: 200, body: pack }));
    expect(await funding.consultFundingShareAction(TOKEN, false)).toEqual({ ok: true, pack });
    expect(sent[0]).toEqual({ method: "POST", path: "/api/v1/funding-shares/consult", body: { token: TOKEN } });
    expect(sentHeaders[0]?.get("Authorization")).toBeNull();
  });

  it("lien expiré ou révoqué : message de l'API, sinon message générique", async () => {
    stubApi(() => ({ status: 410, body: { detail: "Lien expiré.", code: "gone" } }));
    expect(await funding.consultFundingShareAction(TOKEN, true)).toEqual({ ok: false, message: "Lien expiré." });
    stubApi(() => ({ status: 404 }));
    expect(await funding.consultFundingShareAction(TOKEN, true)).toEqual({
      ok: false,
      message: "This viewing link is invalid, expired or revoked.",
    });
  });
});
