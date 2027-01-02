import { afterEach, describe, expect, it, vi } from "vitest";

import { fr } from "@/lib/i18n/fr";
import { IDLE, nextHeadersMock, stubApi } from "@/test/server-actions";

vi.mock("next/headers", () => nextHeadersMock());
vi.mock("next/cache", () => ({ refresh: vi.fn(), revalidatePath: vi.fn() }));

const modules = await import("./modules");
const base = "/api/v1/platform/module-clients/k1/modules";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("modules par client (M5a)", () => {
  it("activation d'un module avec la révision attendue", async () => {
    const sent = stubApi();
    expect(await modules.updateModuleAction("k1", "treasury", true, 4, IDLE)).toEqual({ status: "success", message: fr.common.saved });
    expect(sent).toEqual([{ method: "PUT", path: `${base}/treasury`, body: { enabled: true, expected_revision: 4 } }]);
  });

  it("conflit de révision : message de l'API", async () => {
    stubApi(() => ({ status: 409, body: { detail: "Révision périmée.", code: "stale_revision" } }));
    expect(await modules.updateModuleAction("k1", "treasury", false, 1, IDLE)).toMatchObject({ status: "error", message: "Révision périmée." });
  });

  it("profil appliqué tel quel", async () => {
    const sent = stubApi();
    const body = { profile: "pme", expected_revision: 2 } as unknown as Parameters<typeof modules.applyModuleProfileAction>[1];
    expect(await modules.applyModuleProfileAction("k1", body, IDLE)).toEqual({ status: "success", message: fr.common.saved });
    expect(sent[0]).toEqual({ method: "PUT", path: base, body });
  });
});
