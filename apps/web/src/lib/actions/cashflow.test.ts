import { afterEach, describe, expect, it, vi } from "vitest";

import { fr } from "@/lib/i18n/fr";
import { form, IDLE, nextHeadersMock, stubApi } from "@/test/server-actions";

vi.mock("next/headers", () => nextHeadersMock());
vi.mock("next/cache", () => ({ refresh: vi.fn(), revalidatePath: vi.fn() }));

const cashflow = await import("./cashflow");
const base = "/api/v1/companies/c1/cashflow";
const settings = {
  critical_floor_minor: "5 000 000",
  warning_floor_minor: "20000000",
  default_horizon_days: "60",
  default_scenario: "PRUDENT",
};

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("prévision de trésorerie (3E) : seuils d'alerte", () => {
  it.each([
    [{ critical_floor_minor: "1e3" }, fr.cashflow.settingsInvalidAmounts],
    [{ critical_floor_minor: "0x10" }, fr.cashflow.settingsInvalidAmounts],
    [{ critical_floor_minor: "-5" }, fr.cashflow.settingsInvalidAmounts],
    [{ warning_floor_minor: "12,5" }, fr.cashflow.settingsInvalidAmounts],
    [{ critical_floor_minor: "99999999999999999999" }, fr.cashflow.settingsInvalidAmounts],
    [{ warning_floor_minor: "1000" }, fr.cashflow.settingsInvalid],
    [{ default_horizon_days: "45" }, fr.common.unexpectedError],
    [{ default_scenario: "EUPHORIQUE" }, fr.common.unexpectedError],
  ])("saisie refusée sans appel (%j)", async (change, message) => {
    const sent = stubApi();
    expect(await cashflow.updateCashflowSettingsAction("c1", IDLE, form({ ...settings, ...change }))).toEqual({
      status: "error",
      message,
    });
    expect(sent).toEqual([]);
  });

  it("seuils en chaînes d'entiers ; seuil critique vide = 0, surveillance vide = null", async () => {
    const sent = stubApi();
    expect(await cashflow.updateCashflowSettingsAction("c1", IDLE, form(settings))).toEqual({
      status: "success",
      message: fr.cashflow.settingsSaved,
    });
    await cashflow.updateCashflowSettingsAction(
      "c1",
      IDLE,
      form({ ...settings, critical_floor_minor: "", warning_floor_minor: " " }),
    );
    expect(sent).toEqual([
      {
        method: "PUT",
        path: `${base}/settings`,
        body: {
          critical_floor_minor: "5000000",
          warning_floor_minor: "20000000",
          default_horizon_days: 60,
          default_scenario: "PRUDENT",
        },
      },
      {
        method: "PUT",
        path: `${base}/settings`,
        body: { critical_floor_minor: "0", warning_floor_minor: null, default_horizon_days: 60, default_scenario: "PRUDENT" },
      },
    ]);
  });

  it("droit treasury:manage absent : refus de l'API rendu", async () => {
    stubApi(() => ({ status: 403, body: { detail: "Action non autorisée.", code: "forbidden" } }));
    expect(await cashflow.updateCashflowSettingsAction("c1", IDLE, form(settings))).toEqual({
      status: "error",
      message: "Action non autorisée.",
      errors: [],
    });
  });
});

describe("prévision de trésorerie : instantanés", () => {
  it("scénario de l'écran transmis ; scénario inconnu ramené à NEUTRE", async () => {
    const sent = stubApi(() => ({ status: 201, body: {} }));
    expect(await cashflow.createCashflowSnapshotAction("c1", "OPTIMISTE")).toEqual({
      status: "success",
      message: fr.cashflow.freezeDone,
    });
    await cashflow.createCashflowSnapshotAction("c1", "INCONNU" as never);
    expect(sent.map((request) => request.path)).toEqual([
      `${base}/snapshots?scenario=OPTIMISTE`,
      `${base}/snapshots?scenario=NEUTRE`,
    ]);
  });

  it("instantané refusé : erreur rendue", async () => {
    stubApi(() => ({ status: 409, body: { detail: "Aucun compte de trésorerie.", code: "conflict" } }));
    expect(await cashflow.createCashflowSnapshotAction("c1", "NEUTRE")).toMatchObject({
      status: "error",
      message: "Aucun compte de trésorerie.",
    });
  });
});
