import { afterEach, describe, expect, it, vi } from "vitest";

import { nextHeadersMock, stubApi } from "@/test/server-actions";

vi.mock("server-only", () => ({}));
vi.mock("next/headers", () => nextHeadersMock());

const dal = await import("./dal");
const base = "/api/v1/companies/c1/treasury";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

// Avant correction, `query` était placé hors de `params` : la pagination n'était pas envoyée,
// l'API appliquait ses défauts (100, 50, 100) et l'écran taisait le reste.
describe("trésorerie : pagination réellement transmise à l'API", () => {
  it.each<[string, (offset?: number) => Promise<unknown>, string]>([
    ["mouvements", (offset) => dal.getTreasuryMovements("c1", "b1", offset), `${base}/accounts/b1/movements`],
    ["relevés", (offset) => dal.getTreasuryStatements("c1", "b1", offset), `${base}/accounts/b1/statements`],
    ["lignes d'un relevé", (offset) => dal.getStatementLines("c1", "r1", offset), `${base}/statements/r1/lines`],
  ])("%s : pages de 200 (plafond de l'API), décalage demandé", async (_, call, path) => {
    const sent = stubApi(() => ({ status: 200, body: { items: [], total: 0 } }));
    await call();
    await call(400);
    expect(sent.map((request) => request.path)).toEqual([`${path}?limit=200&offset=0`, `${path}?limit=200&offset=400`]);
  });
});
