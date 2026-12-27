import { afterEach, describe, expect, it, vi } from "vitest";

import { fr } from "@/lib/i18n/fr";
import type { MappingConfig } from "@/lib/import-mapping";
import { nextHeadersMock, sentHeaders, stubApi } from "@/test/server-actions";

vi.mock("next/headers", () => nextHeadersMock());
vi.mock("next/cache", () => ({ refresh: vi.fn(), revalidatePath: vi.fn() }));

const assistant = await import("./import-assistant");
const C = "c1";
const base = `/api/v1/companies/${C}/accounting-import-assistant`;
// La configuration est transmise telle quelle : son contenu est contrôlé par l'API.
const config = { kind: "journal", columns: {} } as unknown as MappingConfig;
const inspection = { encoding: "utf-8", delimiter: ";", rows: [] };

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

function deposit(name: string, content: string | Uint8Array<ArrayBuffer>) {
  const data = new FormData();
  data.set("file", new File([content], name));
  return data;
}

describe("assistant d'import : dépôt du fichier d'origine", () => {
  it.each([
    ["aucun fichier", new FormData(), fr.imports.noFile],
    ["fichier vide", deposit("vide.csv", ""), fr.imports.noFile],
    ["extension refusée", deposit("grand-livre.pdf", "%PDF"), fr.imports.assistant.unsupportedFile],
    ["sans extension", deposit("journal", "a;b"), fr.imports.assistant.unsupportedFile],
    ["plus de 10 Mio", deposit("gros.csv", new Uint8Array(10 * 1024 * 1024 + 1)), fr.imports.tooLarge],
  ])("%s : refus sans appel", async (_, data, message) => {
    const sent = stubApi();
    expect(await assistant.depositSourceAction(C, "journal", data)).toEqual({
      status: "error",
      message,
      errors: [],
      expired: false,
    });
    expect(sent).toEqual([]);
  });

  it("dépôt en corps brut puis première lecture automatique", async () => {
    const sent = stubApi((request) =>
      request.path.endsWith("/inspection") ? { status: 200, body: inspection } : { status: 201, body: { id: "s1" } },
    );
    expect(await assistant.depositSourceAction(C, "journal", deposit("Journal.CSV", "date;compte\n"))).toEqual({
      status: "success",
      sourceId: "s1",
      inspection,
    });
    expect(sent).toEqual([
      { method: "POST", path: `${base}/sources?file_format=csv`, body: "date;compte\n" },
      { method: "POST", path: `${base}/sources/s1/inspection`, body: { kind: "journal", sheet: 0 } },
    ]);
    expect(sentHeaders[0]?.get("Content-Type")).toBe("application/octet-stream");
  });

  it("classeur .xlsx déposé au format xlsx, .txt au format csv", async () => {
    const sent = stubApi((request) =>
      request.path.endsWith("/inspection") ? { status: 200, body: inspection } : { status: 201, body: { id: "s1" } },
    );
    await assistant.depositSourceAction(C, "opening_balance", deposit("balance.xlsx", "PK"));
    await assistant.depositSourceAction(C, "journal", deposit("export.txt", "a"));
    expect(sent.filter((request) => request.path.includes("file_format")).map((request) => request.path)).toEqual([
      `${base}/sources?file_format=xlsx`,
      `${base}/sources?file_format=csv`,
    ]);
  });

  it("dépôt refusé : erreur de l'API, aucune lecture tentée", async () => {
    const sent = stubApi(() => ({ status: 413, body: { detail: "Quota de dépôt atteint.", code: "quota" } }));
    expect(await assistant.depositSourceAction(C, "journal", deposit("j.csv", "a"))).toEqual({
      status: "error",
      message: "Quota de dépôt atteint.",
      errors: [],
      expired: false,
    });
    expect(sent).toHaveLength(1);
  });

  it("lecture échouée après dépôt : 404 signalé comme fichier expiré", async () => {
    stubApi((request) =>
      request.path.endsWith("/inspection")
        ? { status: 404, body: { detail: "Fichier introuvable.", code: "not_found" } }
        : { status: 201, body: { id: "s1" } },
    );
    expect(await assistant.depositSourceAction(C, "journal", deposit("j.csv", "a"))).toMatchObject({
      status: "error",
      expired: true,
    });
  });
});

describe("assistant d'import : lecture, simulation, mise en attente", () => {
  it("relecture avec les options choisies", async () => {
    const sent = stubApi(() => ({ status: 200, body: inspection }));
    const read = { encoding: "windows-1252", delimiter: ",", sheet: 1, header_row: 3 } as const;
    expect(await assistant.inspectSourceAction(C, "s1", "journal", read as never)).toEqual({ status: "success", inspection });
    expect(sent[0]).toEqual({
      method: "POST",
      path: `${base}/sources/s1/inspection`,
      body: { kind: "journal", sheet: 1, encoding: "windows-1252", delimiter: ",", header_row: 3 },
    });
  });

  it("validation refusée : préfixe « Value error, » retiré des messages", async () => {
    stubApi(() => ({ status: 422, body: { detail: [{ msg: "Value error, colonne date absente" }, { msg: "compte requis" }] } }));
    expect(await assistant.simulateSourceAction(C, "s1", config, null)).toEqual({
      status: "error",
      message: fr.common.unexpectedError,
      errors: ["colonne date absente", "compte requis"],
      expired: false,
    });
  });

  it("simulation : configuration et à-nouveaux transmis", async () => {
    const simulation = { entries: 3, warnings: [] };
    const sent = stubApi(() => ({ status: 200, body: simulation }));
    const opening = { date: "2027-01-01" } as never;
    expect(await assistant.simulateSourceAction(C, "s1", config, opening)).toEqual({ status: "success", simulation });
    expect(sent[0]).toEqual({
      method: "POST",
      path: `${base}/sources/s1/simulation`,
      body: { config, opening: { date: "2027-01-01" } },
    });
  });

  it("simulation sur un fichier expiré : expired = true", async () => {
    stubApi(() => ({ status: 404, body: { detail: "Fichier introuvable.", code: "not_found" } }));
    expect(await assistant.simulateSourceAction(C, "s1", config, null)).toMatchObject({ expired: true });
  });

  it("mise en attente puis précontrôle par le circuit d'import existant", async () => {
    const report = { errors: [], warnings: [] };
    const sent = stubApi((request) =>
      request.path.endsWith("/precheck")
        ? { status: 200, body: report }
        : { status: 201, body: { id: "b1", expires_at: "2027-01-02T00:00:00Z" } },
    );
    expect(await assistant.stageMappingAction(C, "s1", config, null, "p1", true)).toEqual({
      status: "success",
      batchId: "b1",
      expiresAt: "2027-01-02T00:00:00Z",
      report,
    });
    expect(sent).toEqual([
      {
        method: "POST",
        path: `${base}/sources/s1/mapping`,
        body: { config, opening: null, profile_id: "p1", acknowledge_warnings: true },
      },
      { method: "POST", path: `/api/v1/companies/${C}/accounting-imports/b1/precheck`, body: undefined },
    ]);
  });

  it("mise en attente refusée : aucun précontrôle ; précontrôle refusé : erreur rendue", async () => {
    let sent = stubApi(() => ({ status: 409, body: { detail: "Avertissements à confirmer.", code: "conflict" } }));
    expect(await assistant.stageMappingAction(C, "s1", config, null, null, false)).toMatchObject({
      status: "error",
      message: "Avertissements à confirmer.",
    });
    expect(sent).toHaveLength(1);
    sent = stubApi((request) =>
      request.path.endsWith("/precheck")
        ? { status: 429, body: { detail: "Trop de précontrôles.", code: "rate_limited" } }
        : { status: 201, body: { id: "b1", expires_at: "2027-01-02T00:00:00Z" } },
    );
    expect(await assistant.stageMappingAction(C, "s1", config, null, null, false)).toEqual({
      status: "error",
      message: "Trop de précontrôles.",
      errors: [],
      expired: false,
    });
  });
});

describe("assistant d'import : profils de correspondance", () => {
  const profile = { id: "p1", name: "Sage", version: 3 };

  it("nouveau profil créé, profil appliqué mis à jour avec la version attendue", async () => {
    const sent = stubApi(() => ({ status: 200, body: profile }));
    expect(await assistant.saveProfileAction(C, "Sage", config, null)).toEqual({ status: "success", profile });
    expect(await assistant.saveProfileAction(C, "Sage", config, { id: "p1", version: 2 })).toEqual({
      status: "success",
      profile,
    });
    expect(sent).toEqual([
      { method: "POST", path: `${base}/profiles`, body: { name: "Sage", config } },
      { method: "PUT", path: `${base}/profiles/p1`, body: { name: "Sage", config, expected_version: 2 } },
    ]);
  });

  it("version périmée : conflit rendu", async () => {
    stubApi(() => ({ status: 409, body: { detail: "Profil modifié entre-temps.", code: "conflict" } }));
    expect(await assistant.saveProfileAction(C, "Sage", config, { id: "p1", version: 1 })).toMatchObject({
      status: "error",
      message: "Profil modifié entre-temps.",
    });
  });

  it("suppression d'un profil", async () => {
    const sent = stubApi(() => ({ status: 204 }));
    expect(await assistant.deleteProfileAction(C, "p1")).toEqual({ status: "success" });
    expect(sent[0]).toMatchObject({ method: "DELETE", path: `${base}/profiles/p1` });
    stubApi(() => ({ status: 404, body: { detail: "Profil introuvable.", code: "not_found" } }));
    expect(await assistant.deleteProfileAction(C, "p1")).toMatchObject({ status: "error", expired: false });
  });
});
