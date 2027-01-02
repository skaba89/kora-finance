import { afterEach, describe, expect, it, vi } from "vitest";

import { form, IDLE, nextHeadersMock, stubApi } from "@/test/server-actions";

vi.mock("next/headers", () => nextHeadersMock());
const refresh = vi.fn();
vi.mock("next/cache", () => ({ refresh: () => refresh(), revalidatePath: vi.fn() }));

const licenses = await import("./licenses");

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
  refresh.mockClear();
});

function offerForm(values: Record<string, string>, modules: string[]): FormData {
  const data = form(values);
  for (const name of modules) data.append("modules", name);
  return data;
}

describe("publication d’une offre (C03)", () => {
  it("transmet code, version, modules et plafonds ; vide = illimité", async () => {
    const sent = stubApi(() => ({ status: 201, body: {} }));
    const result = await licenses.publishOfferAction(
      IDLE,
      offerForm({ code: " pme-pro ", version: "2", active_dossiers: "10", collaborators: "" }, ["accounting", "ai"]),
    );
    expect(result).toEqual({ status: "success", message: "Modifications enregistrées." });
    expect(sent).toEqual([{
      method: "POST",
      path: "/api/v1/platform/commercial-offers",
      body: { code: "pme-pro", version: 2, modules: ["accounting", "ai"], active_dossiers: 10, collaborators: null },
    }]);
    expect(refresh).toHaveBeenCalledOnce();
  });

  it("refuse sans appel une version ou un plafond non entier", async () => {
    const sent = stubApi();
    const invalid: Record<string, string>[] = [
      { code: "a", version: "0" },
      { code: "a", version: "1.5" },
      { code: "a", version: "1", active_dossiers: "-1" },
      { code: "a", version: "1", collaborators: "3,5" },
    ];
    for (const values of invalid) {
      expect(await licenses.publishOfferAction(IDLE, offerForm(values, ["accounting"]))).toEqual({
        status: "error",
        message: "Version et plafonds : nombres entiers positifs uniquement.",
      });
    }
    expect(sent).toEqual([]);
    expect(refresh).not.toHaveBeenCalled();
  });

  it("rend le refus de l’API (version déjà publiée)", async () => {
    stubApi(() => ({ status: 409, body: { detail: "Cette version d'offre existe déjà.", code: "conflit" } }));
    expect(await licenses.publishOfferAction(IDLE, offerForm({ code: "a", version: "1" }, ["accounting"]))).toEqual({
      status: "error",
      message: "Cette version d'offre existe déjà.",
      errors: [],
    });
    expect(refresh).not.toHaveBeenCalled();
  });
});

describe("première attribution d’une licence (C03)", () => {
  const values = {
    offer: "3:pme:pro",
    kind: "paid",
    starts_on: "2027-01-01",
    ends_on: "2028-01-01",
    reason: " Contrat signé ",
  };

  it("décode l’offre « version:code » et transmet type, dates et motif", async () => {
    const sent = stubApi(() => ({ status: 201, body: {} }));
    expect(await licenses.createLicenseAction("c1", IDLE, form(values))).toEqual({
      status: "success",
      message: "Modifications enregistrées.",
    });
    expect(sent).toEqual([{
      method: "POST",
      path: "/api/v1/platform/module-clients/c1/licenses",
      body: {
        offer_code: "pme:pro",
        offer_version: 3,
        kind: "paid",
        starts_on: "2027-01-01",
        ends_on: "2028-01-01",
        reason: "Contrat signé",
      },
    }]);
    expect(refresh).toHaveBeenCalledOnce();
  });

  it("type inconnu = essai ; offre absente ou invalide refusée sans appel", async () => {
    const sent = stubApi(() => ({ status: 201, body: {} }));
    await licenses.createLicenseAction("c1", IDLE, form({ ...values, kind: "gratuit" }));
    expect((sent[0]?.body as { kind: string }).kind).toBe("trial");
    for (const offer of ["", "0:pme", "pme"]) {
      expect(await licenses.createLicenseAction("c1", IDLE, form({ ...values, offer }))).toEqual({
        status: "error",
        message: "Choisissez une version d’offre publiée.",
      });
    }
    expect(sent).toHaveLength(1);
  });

  it("rend le chevauchement refusé par l’API", async () => {
    stubApi(() => ({ status: 409, body: { detail: "Une période commerciale chevauche déjà ces dates.", code: "conflit" } }));
    expect(await licenses.createLicenseAction("c1", IDLE, form(values))).toEqual({
      status: "error",
      message: "Une période commerciale chevauche déjà ces dates.",
      errors: [],
    });
    expect(refresh).not.toHaveBeenCalled();
  });
});

describe("cycle de vie d'une période de licence (M6c10)", () => {
  const base = "/api/v1/platform/module-clients/k1/licenses/l1";
  const REFUS = { status: 409, body: { detail: "État modifié entre-temps.", code: "stale" } };

  it("suspension : état affiché transmis comme état attendu, dans les deux sens", async () => {
    const sent = stubApi();
    await licenses.changeLicenseSuspensionAction("k1", "l1", false, IDLE, form({ reason: "Impayé" }));
    await licenses.changeLicenseSuspensionAction("k1", "l1", true, IDLE, form({ reason: "Réglé" }));
    expect(sent).toEqual([
      { method: "PUT", path: `${base}/suspension`, body: { suspended: true, expected_suspended: false, reason: "Impayé" } },
      { method: "PUT", path: `${base}/suspension`, body: { suspended: false, expected_suspended: true, reason: "Réglé" } },
    ]);
    expect(refresh).toHaveBeenCalledTimes(2);
  });

  it("activation d'un essai : motif seul transmis", async () => {
    const sent = stubApi();
    expect(await licenses.activateLicenseAction("k1", "l1", IDLE, form({ reason: "Contrat signé" }))).toMatchObject({ status: "success" });
    expect(sent[0]).toEqual({ method: "PUT", path: `${base}/activation`, body: { reason: "Contrat signé" } });
  });

  it("renouvellement : payant par défaut, essai sur demande, début jamais transmis", async () => {
    const sent = stubApi(() => ({ status: 201, body: {} }));
    await licenses.renewLicenseAction("k1", "l1", IDLE, form({ ends_on: "2027-12-31", reason: "Reconduction", starts_on: "2020-01-01" }));
    await licenses.renewLicenseAction("k1", "l1", IDLE, form({ ends_on: "2027-03-31", kind: "trial", reason: "Prolongation" }));
    expect(sent.map((r) => r.body)).toEqual([
      { ends_on: "2027-12-31", kind: "paid", reason: "Reconduction" },
      { ends_on: "2027-03-31", kind: "trial", reason: "Prolongation" },
    ]);
    expect(sent[0]?.path).toBe(`${base}/renewals`);
  });

  it("refus de l'API rendu sans rafraîchir la page", async () => {
    stubApi(() => REFUS);
    for (const result of [
      await licenses.changeLicenseSuspensionAction("k1", "l1", false, IDLE, form({})),
      await licenses.activateLicenseAction("k1", "l1", IDLE, form({})),
      await licenses.renewLicenseAction("k1", "l1", IDLE, form({})),
    ]) {
      expect(result).toMatchObject({ status: "error", message: "État modifié entre-temps." });
    }
    expect(refresh).not.toHaveBeenCalled();
  });
});
