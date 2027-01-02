import { afterEach, describe, expect, it, vi } from "vitest";

import { fr } from "@/lib/i18n/fr";
import { form, IDLE, nextHeadersMock, stubApi } from "@/test/server-actions";

vi.mock("next/headers", () => nextHeadersMock());
vi.mock("next/cache", () => ({ refresh: vi.fn(), revalidatePath: vi.fn() }));

const { runIntegrityCheckAction } = await import("./integrity");

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("contrôle d'intégrité (P2-08b)", () => {
  it("exercice passé en paramètre de requête, résultat conservé", async () => {
    const sent = stubApi(() => ({ status: 201, body: {} }));
    expect(await runIntegrityCheckAction("c1", IDLE, form({ fiscal_year_id: "fy1" }))).toEqual({
      status: "success",
      message: fr.integrity.history.recorded,
    });
    expect(sent).toEqual([{ method: "POST", path: "/api/v1/companies/c1/integrity/runs?fiscal_year_id=fy1", body: undefined }]);
  });

  it("rôle insuffisant : refus de l'API rendu", async () => {
    stubApi(() => ({ status: 403, body: { detail: "Action réservée.", code: "forbidden" } }));
    expect(await runIntegrityCheckAction("c1", IDLE, form({ fiscal_year_id: "fy1" }))).toMatchObject({ status: "error", message: "Action réservée." });
  });
});
