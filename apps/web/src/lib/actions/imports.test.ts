import { afterEach, describe, expect, it, vi } from "vitest";

import { fr } from "@/lib/i18n/fr";
import { IDLE, nextHeadersMock, stubApi } from "@/test/server-actions";

vi.mock("next/headers", () => nextHeadersMock());
vi.mock("next/cache", () => ({ refresh: vi.fn(), revalidatePath: vi.fn() }));

const imports = await import("./imports");
const C = "c1";
const base = `/api/v1/companies/${C}/accounting-imports`;

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

function upload(options: Record<string, string>, content: BlobPart = "JournalCode|EcritureDate\n", size?: number): FormData {
  const data = new FormData();
  const file = new File([content], "grand-livre.txt");
  if (size !== undefined) Object.defineProperty(file, "size", { value: size });
  data.set("file", file);
  for (const [name, value] of Object.entries(options)) data.set(name, value);
  return data;
}

describe("dépôt et précontrôle d'un import comptable", () => {
  it.each([
    ["sans fichier", new FormData(), fr.imports.noFile],
    ["fichier au-delà de 10 Mo", upload({ format: "fec", delimiter: "pipe" }, "x", 10 * 1024 * 1024 + 1), fr.imports.tooLarge],
    ["format inconnu", upload({ format: "ods", delimiter: "pipe" }), fr.imports.invalidOptions],
    ["séparateur inconnu", upload({ format: "fec", delimiter: "virgule" }), fr.imports.invalidOptions],
  ])("%s : refus sans appel", async (_name, data, message) => {
    const sent = stubApi();
    expect(await imports.precheckImportAction(C, IDLE, data)).toEqual({ status: "error", message });
    expect(sent).toEqual([]);
  });

  it("FEC tabulé : corps brut déposé, puis précontrôle confié au worker", async () => {
    const sent = stubApi((r) =>
      r.path.endsWith("/jobs")
        ? { status: 202, body: { id: "j1" } }
        : { status: 201, body: { id: "b1", expires_at: "2026-12-28T00:00:00Z" } },
    );
    const state = await imports.precheckImportAction(C, IDLE, upload({ format: "fec", delimiter: "tab" }));
    expect(state).toEqual({ status: "started", batchId: "b1", jobId: "j1", expiresAt: "2026-12-28T00:00:00Z" });
    expect(sent).toEqual([
      {
        method: "POST",
        path: `${base}?file_format=fec&source_currency=GNF&fec_delimiter=%09`,
        body: "JournalCode|EcritureDate\n",
      },
      { method: "POST", path: `${base}/b1/jobs`, body: { kind: "precheck" } },
    ]);
  });

  it("CSV : séparateur FEC ignoré (barre verticale par défaut)", async () => {
    const sent = stubApi((r) => (r.path.endsWith("/jobs") ? { status: 202, body: { id: "j1" } } : { status: 201, body: { id: "b1", expires_at: "x" } }));
    await imports.precheckImportAction(C, IDLE, upload({ format: "csv", delimiter: "tab" }));
    expect(sent[0]?.path).toBe(`${base}?file_format=csv&source_currency=GNF&fec_delimiter=%7C`);
  });

  it("dépôt refusé : le travail de fond n'est pas lancé", async () => {
    const sent = stubApi(() => ({ status: 429, body: { detail: "Quota d'imports atteint." } }));
    expect(await imports.precheckImportAction(C, IDLE, upload({ format: "xlsx", delimiter: "pipe" }))).toEqual({
      status: "error",
      message: "Quota d'imports atteint.",
    });
    expect(sent).toHaveLength(1);
  });

  it("lancement du précontrôle refusé : erreur rendue", async () => {
    stubApi((r) => (r.path.endsWith("/jobs") ? { status: 409, body: { detail: "Déjà en cours." } } : { status: 201, body: { id: "b1", expires_at: "x" } }));
    expect(await imports.precheckImportAction(C, IDLE, upload({ format: "fec", delimiter: "pipe" }))).toEqual({
      status: "error",
      message: "Déjà en cours.",
    });
  });
});

describe("suite d'un import", () => {
  it("confirmation et annulation : résultat de l'API rendu ; double confirmation refusée", async () => {
    stubApi(() => ({ status: 200, body: { entries_created: 12 } }));
    expect(await imports.confirmImportAction(C, "b1")).toEqual({ status: "success", confirmation: { entries_created: 12 } });
    expect(await imports.cancelImportAction(C, "b1")).toEqual({ status: "success", cancellation: { entries_created: 12 } });
    stubApi(() => ({ status: 409, body: { detail: "Import déjà confirmé." } }));
    expect(await imports.confirmImportAction(C, "b1")).toEqual({ status: "error", message: "Import déjà confirmé." });
    expect(await imports.cancelImportAction(C, "b1")).toEqual({ status: "error", message: "Import déjà confirmé." });
  });

  it("travail de fond : confirmation par /jobs, validation en masse par /post-job", async () => {
    const sent = stubApi(() => ({ status: 202, body: { id: "j2", status: "queued" } }));
    expect(await imports.startImportJobAction(C, "b1", "confirm")).toEqual({ status: "success", job: { id: "j2", status: "queued" } });
    await imports.startImportJobAction(C, "b1", "post");
    expect(sent.map((r) => [r.path, r.body])).toEqual([
      [`${base}/b1/jobs`, { kind: "confirm" }],
      [`${base}/b1/post-job`, undefined],
    ]);
  });

  it("suivi du travail et erreur sans détail : texte générique", async () => {
    stubApi(() => ({ status: 200, body: { id: "j2", status: "done" } }));
    expect(await imports.readImportJobAction(C, "b1", "j2")).toEqual({ status: "success", job: { id: "j2", status: "done" } });
    stubApi(() => ({ status: 500, body: {} }));
    expect(await imports.readImportJobAction(C, "b1", "j2")).toEqual({ status: "error", message: fr.common.unexpectedError });
    expect(await imports.startImportJobAction(C, "b1", "post")).toEqual({ status: "error", message: fr.common.unexpectedError });
  });

  it("rapport persisté : champs du rapport seuls, pagination des anomalies", async () => {
    const page = {
      rows: 3,
      entries: 1,
      debit: "1000",
      credit: "1000",
      valid: true,
      issue_count: 0,
      issues: [],
      has_more: true,
      limit: 200,
      offset: 0,
    };
    const sent = stubApi(() => ({ status: 200, body: page }));
    expect(await imports.readImportReportAction(C, "b1")).toEqual({
      status: "success",
      report: { rows: 3, entries: 1, debit: "1000", credit: "1000", valid: true, issue_count: 0, issues: [] },
    });
    expect(await imports.loadMoreIssuesAction(C, "b1", 200)).toEqual({ status: "success", issues: [], hasMore: true });
    expect(sent.map((r) => r.path)).toEqual([
      `${base}/b1/precheck?limit=200&offset=0`,
      `${base}/b1/precheck?limit=200&offset=200`,
    ]);
    stubApi(() => ({ status: 404, body: { detail: "Import expiré." } }));
    expect(await imports.readImportReportAction(C, "b1")).toEqual({ status: "error", message: "Import expiré." });
    expect(await imports.loadMoreIssuesAction(C, "b1", 0)).toEqual({ status: "error", message: "Import expiré." });
  });
});
