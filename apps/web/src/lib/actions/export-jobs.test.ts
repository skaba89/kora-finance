import { afterEach, describe, expect, it, vi } from "vitest";

import { fr } from "@/lib/i18n/fr";
import { form, IDLE, nextHeadersMock, stubApi } from "@/test/server-actions";

vi.mock("next/headers", () => nextHeadersMock());
vi.mock("next/cache", () => ({ refresh: vi.fn(), revalidatePath: vi.fn() }));

const { requestExportJobAction } = await import("./export-jobs");
const FY = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("exports préparés (L16b)", () => {
  it.each([
    [{ kind: "inconnu", format: "pdf", fiscal_year_id: FY }],
    [{ kind: "balance", format: "csv", fiscal_year_id: FY }],
    [{ kind: "balance", format: "pdf", fiscal_year_id: "pas-un-uuid" }],
    [{ kind: "balance", format: "pdf", fiscal_year_id: FY, account_id: FY }],
  ])("demande invalide refusée sans appel (%#)", async (values) => {
    const sent = stubApi();
    expect(await requestExportJobAction("c1", IDLE, form(values))).toEqual({ status: "error", message: fr.exportJobs.invalid });
    expect(sent).toEqual([]);
  });

  it("grand livre d'un compte sur une période : mis en file", async () => {
    const sent = stubApi(() => ({ status: 202, body: {} }));
    const values = form({ kind: "grand-livre", format: "xlsx", fiscal_year_id: FY, date_from: "2026-01-01", date_to: "2026-06-30", account_id: FY });
    expect(await requestExportJobAction("c1", IDLE, values)).toEqual({ status: "success", message: fr.exportJobs.queuedMessage });
    expect(sent[0]).toEqual({
      method: "POST",
      path: "/api/v1/companies/c1/export-jobs",
      body: { kind: "grand-livre", file_format: "xlsx", fiscal_year_id: FY, date_from: "2026-01-01", date_to: "2026-06-30", account_id: FY },
    });
  });

  it("quota atteint : message de l'API", async () => {
    stubApi(() => ({ status: 429, body: { detail: "Trop d'exports en cours.", code: "quota" } }));
    expect(await requestExportJobAction("c1", IDLE, form({ kind: "tft", format: "pdf", fiscal_year_id: FY }))).toMatchObject({
      status: "error",
      message: "Trop d'exports en cours.",
    });
  });
});
