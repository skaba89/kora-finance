import { afterEach, describe, expect, it, vi } from "vitest";

import { fr } from "@/lib/i18n/fr";
import { LANDING } from "@/lib/landing";
import { form, IDLE, nextHeadersMock, stubApi } from "@/test/server-actions";

vi.mock("next/headers", () => nextHeadersMock());
vi.mock("next/cache", () => ({ refresh: vi.fn(), revalidatePath: vi.fn() }));

const prospects = await import("./prospects");

const VALID = {
  full_name: "Aïssatou Diallo",
  company: "Kankan Négoce SARL",
  email: "contact@exemple.test",
  sector: "commerce",
  company_size: "10-49",
  consent: "on",
};

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("demande de démonstration (L15b)", () => {
  it.each([
    [{ ...VALID, consent: "" }],
    [{ ...VALID, sector: "casino" }],
    [{ ...VALID, company_size: "5000" }],
    [{ ...VALID, email: " " }],
  ])("formulaire incomplet ou hors liste refusé sans appel (%#)", async (values) => {
    const sent = stubApi();
    expect(await prospects.requestDemoAction("fr", IDLE, form(values))).toEqual({
      status: "error",
      message: LANDING.fr.demo.invalid,
    });
    expect(sent).toEqual([]);
  });

  it("demande transmise avec champs facultatifs à null et champ piège tel quel", async () => {
    const sent = stubApi(() => ({ status: 201, body: {} }));
    expect(await prospects.requestDemoAction("en", IDLE, form({ ...VALID, phone: "+224 620 00 00 00" }))).toEqual({
      status: "success",
      message: LANDING.en.demo.success,
    });
    expect(sent[0]).toEqual({
      method: "POST",
      path: "/api/v1/demo-requests",
      body: {
        full_name: "Aïssatou Diallo",
        company: "Kankan Négoce SARL",
        job_title: null,
        email: "contact@exemple.test",
        phone: "+224 620 00 00 00",
        sector: "commerce",
        company_size: "10-49",
        need: null,
        locale: "en",
        consent: true,
        website: "",
      },
    });
  });

  it("suivi : statut hors liste refusé, statut connu transmis", async () => {
    const sent = stubApi();
    expect(await prospects.changeDemoStatusAction("r1", IDLE, form({ status: "WON" }))).toEqual({
      status: "error",
      message: fr.common.unexpectedError,
    });
    expect(sent).toEqual([]);
    expect(await prospects.changeDemoStatusAction("r1", IDLE, form({ status: "QUALIFIED" }))).toEqual({
      status: "success",
      message: fr.common.saved,
    });
    expect(sent[0]).toEqual({ method: "PUT", path: "/api/v1/platform/demo-requests/r1/status", body: { status: "QUALIFIED" } });
  });
});
