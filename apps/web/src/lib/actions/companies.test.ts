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

const companies = await import("./companies");
const C = "c1";
const base = `/api/v1/companies/${C}`;
const saved = { status: "success", message: fr.common.saved };

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("dossiers : création et fiche", () => {
  it("création : GNF imposé, facultatifs vides à null, premier exercice, redirection", async () => {
    const sent = stubApi(() => ({ status: 201, body: { id: "c9" } }));
    await expect(
      companies.createCompanyAction(
        IDLE,
        form({
          legal_name: " Boulangerie du Niger ",
          legal_form: "SARL",
          nif: "123456",
          fiscal_year_start: "2027-01-01",
          fiscal_year_end: "2027-12-31",
        }),
      ),
    ).rejects.toThrow("redirection:/dossiers/c9");
    expect(sent[0]).toEqual({
      method: "POST",
      path: "/api/v1/companies",
      body: {
        legal_name: "Boulangerie du Niger",
        legal_form: "SARL",
        trade_name: null,
        rccm: null,
        nif: "123456",
        address: null,
        city: null,
        phone: null,
        currency: "GNF",
        first_fiscal_year: { start_date: "2027-01-01", end_date: "2027-12-31" },
      },
    });
  });

  it("création : exercice incomplet non transmis, cabinet transmis s'il est choisi", async () => {
    const sent = stubApi(() => ({ status: 201, body: { id: "c9" } }));
    await expect(
      companies.createCompanyAction(
        IDLE,
        form({ legal_name: "Atelier", legal_form: "SA", firm_id: "f1", fiscal_year_start: "2027-01-01" }),
      ),
    ).rejects.toThrow();
    expect(sent[0]?.body).toMatchObject({ firm_id: "f1", first_fiscal_year: null });
  });

  it("création refusée : erreur de l'API rendue, aucune redirection", async () => {
    stubApi(() => ({ status: 409, body: { detail: "Ce NIF est déjà utilisé.", code: "conflict" } }));
    expect(await companies.createCompanyAction(IDLE, form({ legal_name: "X", legal_form: "SA" }))).toEqual({
      status: "error",
      message: "Ce NIF est déjà utilisé.",
      errors: [],
    });
  });

  it("mise à jour de la fiche, exercice et compte : routes et corps", async () => {
    const sent = stubApi();
    expect(await companies.updateCompanyAction(C, IDLE, form({ legal_name: "Atelier", legal_form: "SA", city: "Conakry" }))).toEqual(saved);
    expect(await companies.createFiscalYearAction(C, IDLE, form({ start_date: "2028-01-01", end_date: "2028-12-31" }))).toEqual(saved);
    expect(await companies.createAccountAction(C, IDLE, form({ number: "521100", label: "Banque Ecobank" }))).toEqual(saved);
    expect(await companies.toggleAccountAction(C, "a1", false, IDLE)).toEqual(saved);
    expect(sent).toEqual([
      {
        method: "PATCH",
        path: base,
        body: {
          legal_name: "Atelier",
          legal_form: "SA",
          trade_name: null,
          rccm: null,
          nif: null,
          address: null,
          city: "Conakry",
          phone: null,
        },
      },
      { method: "POST", path: `${base}/fiscal-years`, body: { start_date: "2028-01-01", end_date: "2028-12-31" } },
      { method: "POST", path: `${base}/accounts`, body: { number: "521100", label: "Banque Ecobank" } },
      { method: "PATCH", path: `${base}/accounts/a1`, body: { is_active: false } },
    ]);
  });

  it("alerte de fin d'exercice : création de l'exercice proposé par la route existante", async () => {
    const sent = stubApi();
    expect(await companies.createProposedFiscalYearAction(C, "2027-01-01", "2027-12-31", IDLE)).toEqual(saved);
    expect(sent).toEqual([
      { method: "POST", path: `${base}/fiscal-years`, body: { start_date: "2027-01-01", end_date: "2027-12-31" } },
    ]);
  });

  it("exercice proposé refusé (409 chevauchement) : message de l'API", async () => {
    stubApi(() => ({ status: 409, body: { detail: "Cet exercice chevauche un exercice existant.", code: "conflict" } }));
    expect(await companies.createProposedFiscalYearAction(C, "2027-01-01", "2027-12-31", IDLE)).toEqual({
      status: "error",
      message: "Cet exercice chevauche un exercice existant.",
      errors: [],
    });
  });

  it("exercice refusé (422) : messages de validation transmis", async () => {
    stubApi(() => ({ status: 422, body: { detail: [{ msg: "Value error, chevauchement" }] } }));
    const state = await companies.createFiscalYearAction(C, IDLE, form({ start_date: "2028-01-01", end_date: "2027-12-31" }));
    expect(state).toEqual({ status: "error", message: fr.common.unexpectedError, errors: ["Value error, chevauchement"] });
  });
});

describe("taux de taxes", () => {
  it.each(["", "18 %", "abc", "100,001", "101"])("taux invalide %j refusé sans appel", async (rate) => {
    const sent = stubApi();
    expect(await companies.addTaxRateAction(C, IDLE, form({ rate }))).toEqual({ status: "error", message: fr.taxes.rateHint });
    expect(sent).toEqual([]);
  });

  it("taux en points de base, code en majuscules, nature fermée", async () => {
    const sent = stubApi(() => ({ status: 201, body: {} }));
    await companies.addTaxRateAction(
      C,
      IDLE,
      form({ code: "tva_normal", label: "TVA", kind: "TVA", rate: "18", valid_from: "2027-01-01", collected_account_number: "4431" }),
    );
    await companies.addTaxRateAction(C, IDLE, form({ code: "x", label: "Autre", kind: "N'IMPORTE", rate: "2,5", valid_from: "2027-01-01" }));
    expect(sent.map((request) => request.body)).toEqual([
      {
        code: "TVA_NORMAL",
        label: "TVA",
        kind: "TVA",
        rate_basis_points: 1800,
        valid_from: "2027-01-01",
        collected_account_number: "4431",
        deductible_account_number: null,
        note: null,
      },
      {
        code: "X",
        label: "Autre",
        kind: "AUTRE",
        rate_basis_points: 250,
        valid_from: "2027-01-01",
        collected_account_number: null,
        deductible_account_number: null,
        note: null,
      },
    ]);
  });

  it("vérification d'un taux", async () => {
    const sent = stubApi();
    expect(await companies.verifyTaxRateAction(C, "t1", IDLE)).toEqual(saved);
    expect(sent[0]).toMatchObject({ method: "POST", path: `${base}/tax-rates/t1/verification` });
  });
});

describe("membres et invitations", () => {
  it("rôle inconnu ramené à PME_LECTEUR, membre existant ajouté", async () => {
    const sent = stubApi(() => ({ status: 201, body: { status: "member" } }));
    expect(await companies.addMemberAction(C, IDLE, form({ email: "a@essai.gn", role: "SUPER_ADMIN" }))).toEqual({
      status: "success",
      message: fr.members.added,
    });
    expect(sent[0]).toEqual({ method: "POST", path: `${base}/members`, body: { email: "a@essai.gn", role: "PME_LECTEUR" } });
  });

  it("rôles métier transmis tels quels à l'API", async () => {
    const sent = stubApi(() => ({ status: 201, body: { status: "member" } }));
    for (const role of ["PME_COMMERCIAL", "PME_ACHETEUR", "PME_APPROBATEUR", "PME_CAISSIER", "PME_RH"]) {
      await companies.addMemberAction(C, IDLE, form({ email: "c@essai.gn", role }));
      await companies.changeMemberRoleAction(C, "m1", IDLE, form({ role }));
    }
    expect(sent.map(({ body }) => (body as { role: string }).role)).toEqual([
      "PME_COMMERCIAL", "PME_COMMERCIAL",
      "PME_ACHETEUR", "PME_ACHETEUR",
      "PME_APPROBATEUR", "PME_APPROBATEUR",
      "PME_CAISSIER", "PME_CAISSIER",
      "PME_RH", "PME_RH",
    ]);
  });

  it("invitation mise en file : succès avec l'adresse", async () => {
    stubApi(() => ({ status: 201, body: { status: "invited", email_queued: true, invitation: { email: "b@essai.gn" } } }));
    expect(await companies.addMemberAction(C, IDLE, form({ email: "b@essai.gn", role: "PME_COMPTABLE" }))).toEqual({
      status: "success",
      message: "Invitation envoyée à b@essai.gn.",
    });
  });

  it("invitation créée mais email non parti : signalé en erreur, jamais en succès", async () => {
    stubApi(() => ({ status: 201, body: { status: "invited", email_queued: false, invitation: { email: "b@essai.gn" } } }));
    const state = await companies.addMemberAction(C, IDLE, form({ email: "b@essai.gn", role: "PME_COMPTABLE" }));
    expect(state).toEqual({ status: "error", message: fr.members.invitedNotQueued.replace("{email}", "b@essai.gn") });
  });

  it("ajout refusé par l'API : erreur rendue", async () => {
    stubApi(() => ({ status: 429, body: { detail: "Trop d'invitations.", code: "rate_limited" } }));
    expect(await companies.addMemberAction(C, IDLE, form({ email: "b@essai.gn" }))).toMatchObject({
      status: "error",
      message: "Trop d'invitations.",
    });
  });

  it("renvoi, révocation, changement de rôle et retrait : routes", async () => {
    const sent = stubApi(() => ({ status: 204 }));
    expect(await companies.resendInvitationAction(C, "i1", IDLE)).toEqual({ status: "success", message: fr.members.resent });
    expect(await companies.revokeInvitationAction(C, "i1", IDLE)).toEqual(saved);
    expect(await companies.changeMemberRoleAction(C, "m1", IDLE, form({ role: "PME_DIRIGEANT" }))).toEqual(saved);
    await companies.changeMemberRoleAction(C, "m1", IDLE, form({ role: "CABINET_ADMIN" }));
    expect(await companies.removeMemberAction(C, "m1", IDLE)).toEqual(saved);
    expect(sent.map(({ method, path, body }) => [method, path, body])).toEqual([
      ["POST", `${base}/invitations/i1/resend`, undefined],
      ["DELETE", `${base}/invitations/i1`, undefined],
      ["PATCH", `${base}/members/m1`, { role: "PME_DIRIGEANT" }],
      ["PATCH", `${base}/members/m1`, { role: "PME_LECTEUR" }],
      ["DELETE", `${base}/members/m1`, undefined],
    ]);
  });

  it("dernier dirigeant : retrait refusé et renvoi en échec rendus", async () => {
    stubApi(() => ({ status: 409, body: { detail: "Le dossier doit garder un dirigeant.", code: "conflict" } }));
    expect(await companies.removeMemberAction(C, "m1", IDLE)).toMatchObject({
      status: "error",
      message: "Le dossier doit garder un dirigeant.",
    });
    expect(await companies.resendInvitationAction(C, "i1", IDLE)).toMatchObject({ status: "error" });
  });
});

describe("vérification de la chaîne d'audit", () => {
  it.each([
    [true, "success"],
    [false, "error"],
  ])("chaîne ok=%s → %s, rapport joint", async (ok, status) => {
    const report = { ok, checked: 12, first_broken_id: ok ? null : "e7" };
    const sent = stubApi(() => ({ status: 200, body: report }));
    expect(await companies.verifyAuditChainAction(C, IDLE)).toEqual({ status, data: report });
    expect(sent[0]).toMatchObject({ method: "GET", path: `${base}/audit-events/verification` });
  });

  it("vérification impossible : erreur de l'API", async () => {
    stubApi(() => ({ status: 404, body: { detail: "Dossier introuvable.", code: "not_found" } }));
    expect(await companies.verifyAuditChainAction(C, IDLE)).toMatchObject({ status: "error", message: "Dossier introuvable." });
  });
});
