import { afterEach, describe, expect, it, vi } from "vitest";

import { fr } from "@/lib/i18n/fr";
import { form, IDLE, nextHeadersMock, stubApi } from "@/test/server-actions";

vi.mock("next/headers", () => nextHeadersMock());
vi.mock("next/cache", () => ({ refresh: vi.fn(), revalidatePath: vi.fn() }));

const { addPurchaseApprovalRuleAction } = await import("./purchase-budgets");
const t = fr.purchaseBudgets;

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("règles d'approbation des achats (L04)", () => {
  it.each(["", "0", "100,01", "abc", "12,345"])("seuil d'alerte %j refusé sans appel", async (percent) => {
    const sent = stubApi();
    expect(await addPurchaseApprovalRuleAction("c1", IDLE, form({ budget_alert_percent: percent }))).toEqual({
      status: "error",
      message: t.alertInvalid,
    });
    expect(sent).toEqual([]);
  });

  it.each(["0", "12,5", "-3"])("seuil de double approbation %j refusé", async (threshold) => {
    const sent = stubApi();
    const values = form({ budget_alert_percent: "80", dual_approval_threshold_ttc: threshold });
    expect(await addPurchaseApprovalRuleAction("c1", IDLE, values)).toEqual({ status: "error", message: t.thresholdInvalid });
    expect(sent).toEqual([]);
  });

  it("pourcentage en points de base, seuil en chaîne, note facultative", async () => {
    const sent = stubApi(() => ({ status: 201, body: {} }));
    const values = form({ effective_from: "2027-01-01", budget_alert_percent: "80,5", dual_approval_threshold_ttc: "5 000 000" });
    expect(await addPurchaseApprovalRuleAction("c1", IDLE, values)).toEqual({ status: "success", message: t.ruleAdded });
    expect(sent[0]).toEqual({
      method: "POST",
      path: "/api/v1/companies/c1/purchase-approval-rules",
      body: { effective_from: "2027-01-01", dual_approval_threshold_ttc: "5000000", budget_alert_bp: 8050, note: null },
    });
  });

  it("sans seuil : aucune double approbation demandée", async () => {
    const sent = stubApi(() => ({ status: 201, body: {} }));
    await addPurchaseApprovalRuleAction("c1", IDLE, form({ effective_from: "2027-02-01", budget_alert_percent: "100", note: " Conseil " }));
    expect(sent[0]?.body).toMatchObject({ dual_approval_threshold_ttc: null, budget_alert_bp: 10000, note: "Conseil" });
  });
});
