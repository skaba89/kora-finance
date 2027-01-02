import { afterEach, describe, expect, it, vi } from "vitest";

import { fr } from "@/lib/i18n/fr";
import { form, IDLE, nextHeadersMock, stubApi } from "@/test/server-actions";

vi.mock("next/headers", () => nextHeadersMock());
vi.mock("next/cache", () => ({ refresh: vi.fn(), revalidatePath: vi.fn() }));

const partners = await import("./partners");
const base = "/api/v1/companies/c1/partners";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("référentiel des tiers (4A)", () => {
  it("création : champs vides omis, rôles lus dans les cases", async () => {
    const sent = stubApi(() => ({ status: 201, body: {} }));
    const values = form({ name: " SOGUICOM SARL ", is_supplier: "on", email: "compta@soguicom.test", tax_id: "" });
    expect(await partners.createPartnerAction("c1", IDLE, values)).toEqual({ status: "success", message: fr.common.saved });
    expect(sent[0]).toEqual({
      method: "POST",
      path: base,
      body: { name: "SOGUICOM SARL", is_client: false, is_supplier: true, is_active: true, email: "compta@soguicom.test" },
    });
  });

  it("modification : champs vidés envoyés à null, actif selon la case", async () => {
    const sent = stubApi();
    const values = form({ name: "SOGUICOM", is_client: "on", phone: "", default_client_account_id: "acc-411" });
    expect(await partners.updatePartnerAction("c1", "p1", IDLE, values)).toEqual({ status: "success", message: fr.common.saved });
    expect(sent[0]).toEqual({
      method: "PATCH",
      path: `${base}/p1`,
      body: {
        name: "SOGUICOM",
        is_client: true,
        is_supplier: false,
        tax_id: null,
        rccm: null,
        address: null,
        email: null,
        phone: null,
        contact_name: null,
        default_client_account_id: "acc-411",
        default_supplier_account_id: null,
        notes: null,
        is_active: false,
      },
    });
  });

  it("désactivation sans suppression", async () => {
    const sent = stubApi();
    expect(await partners.setPartnerActiveAction("c1", "p1", false, IDLE)).toEqual({ status: "success", message: fr.common.saved });
    expect(sent[0]).toEqual({ method: "PATCH", path: `${base}/p1`, body: { is_active: false } });
  });

  it("refus de l'API (doublon, droits) rendu pour les trois actions", async () => {
    stubApi(() => ({ status: 409, body: { detail: "Ce tiers existe déjà.", code: "duplicate" } }));
    expect(await partners.createPartnerAction("c1", IDLE, form({ name: "X" }))).toMatchObject({ status: "error", message: "Ce tiers existe déjà." });
    expect(await partners.updatePartnerAction("c1", "p1", IDLE, form({ name: "X" }))).toMatchObject({ status: "error" });
    expect(await partners.setPartnerActiveAction("c1", "p1", true, IDLE)).toMatchObject({ status: "error" });
  });
});
