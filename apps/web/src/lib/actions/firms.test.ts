import { afterEach, describe, expect, it, vi } from "vitest";

import { form, IDLE, nextHeadersMock, stubApi } from "@/test/server-actions";

vi.mock("next/headers", () => nextHeadersMock());
vi.mock("next/cache", () => ({ refresh: vi.fn(), revalidatePath: vi.fn() }));
vi.mock("next/navigation", () => ({
  redirect: (url: string) => {
    throw new Error(`redirection:${url}`);
  },
}));

const firms = await import("./firms");

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("cabinets comptables", () => {
  it("création : nom exigé, puis ouverture du cabinet", async () => {
    const sent = stubApi(() => ({ status: 201, body: { id: "f9" } }));
    expect(await firms.createFirmAction(IDLE, form({ name: "  " }))).toEqual({
      status: "error",
      message: "Renseignez le nom du cabinet.",
    });
    expect(sent).toEqual([]);
    await expect(firms.createFirmAction(IDLE, form({ name: " Cabinet Kaloum " }))).rejects.toThrow("redirection:/cabinets/f9");
    expect(sent[0]).toEqual({ method: "POST", path: "/api/v1/firms", body: { name: "Cabinet Kaloum" } });
  });

  it("création refusée : erreur rendue", async () => {
    stubApi(() => ({ status: 403, body: { detail: "Création réservée.", code: "forbidden" } }));
    expect(await firms.createFirmAction(IDLE, form({ name: "X" }))).toEqual({
      status: "error",
      message: "Création réservée.",
      errors: [],
    });
  });

  it("affectation : collaborateur et dossier exigés", async () => {
    const sent = stubApi();
    expect(await firms.assignFirmCollaboratorAction("f1", IDLE, form({ company_id: "c1" }))).toEqual({
      status: "error",
      message: "Sélectionnez un collaborateur et un dossier.",
    });
    expect(sent).toEqual([]);
    expect(await firms.assignFirmCollaboratorAction("f1", IDLE, form({ firm_membership_id: "m1", company_id: "c1" }))).toEqual({
      status: "success",
      message: "Collaborateur affecté au dossier.",
    });
    expect(sent[0]).toEqual({
      method: "POST",
      path: "/api/v1/firms/f1/assignments",
      body: { firm_membership_id: "m1", company_id: "c1" },
    });
  });

  it("ajout d'un collaborateur : adresse exigée, rôle collaborateur imposé", async () => {
    const sent = stubApi();
    expect(await firms.addFirmMemberAction("f1", IDLE, form({ email: "" }))).toMatchObject({ status: "error" });
    expect(await firms.addFirmMemberAction("f1", IDLE, form({ email: " a@cabinet.gn " }))).toEqual({
      status: "success",
      message: "Collaborateur ajouté au cabinet.",
    });
    expect(sent).toEqual([
      { method: "POST", path: "/api/v1/firms/f1/members", body: { email: "a@cabinet.gn", role: "CABINET_COLLABORATEUR" } },
    ]);
  });

  it("retraits d'une affectation et d'un collaborateur : routes et messages", async () => {
    const sent = stubApi(() => ({ status: 204 }));
    expect(await firms.revokeFirmAssignmentAction("f1", "a1", IDLE)).toEqual({
      status: "success",
      message: "Accès au dossier retiré pour ce collaborateur.",
    });
    expect(await firms.revokeFirmMemberAction("f1", "m1", IDLE)).toEqual({
      status: "success",
      message: "Collaborateur retiré du cabinet et des dossiers associés.",
    });
    expect(sent.map(({ method, path }) => [method, path])).toEqual([
      ["DELETE", "/api/v1/firms/f1/assignments/a1"],
      ["DELETE", "/api/v1/firms/f1/members/m1"],
    ]);
  });

  it("administrateur seul : le refus de l'API est rendu à chaque action", async () => {
    stubApi(() => ({ status: 404, body: { detail: "Introuvable.", code: "not_found" } }));
    const refused = { status: "error", message: "Introuvable.", errors: [] };
    expect(await firms.assignFirmCollaboratorAction("f1", IDLE, form({ firm_membership_id: "m1", company_id: "c1" }))).toEqual(refused);
    expect(await firms.addFirmMemberAction("f1", IDLE, form({ email: "a@b.gn" }))).toEqual(refused);
    expect(await firms.revokeFirmAssignmentAction("f1", "a1", IDLE)).toEqual(refused);
    expect(await firms.revokeFirmMemberAction("f1", "m1", IDLE)).toEqual(refused);
  });
});
