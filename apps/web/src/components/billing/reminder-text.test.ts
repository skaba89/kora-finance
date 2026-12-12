import { describe, expect, it } from "vitest";

import { formatMoney } from "@/lib/format";

import {
  buildBillingReminderMailto,
  buildBillingReminderSubject,
  buildBillingReminderText,
} from "./reminder-text";

const base = {
  companyName: "SARL Diguiya",
  invoiceNumber: "FAC-2026-000042",
  dueDate: "2026-11-15",
  remaining: "413000",
  currency: "GNF",
} as const;

describe("buildBillingReminderText", () => {
  it("inclut destinataire, n° facture, échéance et reste dû exact (FR)", () => {
    const remaining = formatMoney(BigInt(base.remaining), "GNF", "fr");
    const text = buildBillingReminderText({ ...base, locale: "fr" });
    expect(text).toContain("Bonjour SARL Diguiya");
    expect(text).toContain("FAC-2026-000042");
    expect(text).toContain(remaining);
    expect(text).toMatch(/413\s000\sGNF/);
    expect(text).not.toMatch(/413[,.]000/); // GNF sans décimale flottante
    expect(text).toContain("15/11/2026");
    expect(text).toContain("aucun email automatique");
  });

  it("préserve un montant au-delà de Number.MAX_SAFE_INTEGER", () => {
    const remaining = "9007199254740993";
    const formatted = formatMoney(BigInt(remaining), "GNF", "fr");
    const text = buildBillingReminderText({
      ...base,
      remaining,
      locale: "fr",
    });
    expect(formatted).toBe("9\u202f007\u202f199\u202f254\u202f740\u202f993 GNF");
    expect(text).toContain(formatted);
    expect(text).not.toContain("9007199254740992"); // pas de perte de précision Number
  });

  it("génère la version anglaise avec formatMoney en-GB", () => {
    const remaining = formatMoney(BigInt(base.remaining), "GNF", "en");
    const text = buildBillingReminderText({ ...base, locale: "en" });
    expect(text).toContain("Dear SARL Diguiya");
    expect(text).toContain(remaining);
    expect(text).toContain("15/11/2026");
    expect(text).toContain("no automatic email was sent");
  });
});

describe("buildBillingReminderSubject / mailto", () => {
  it("compose un objet FR/EN et un mailto sans destinataire ni SMTP", () => {
    expect(buildBillingReminderSubject({ ...base, locale: "fr" })).toBe(
      "Relance — facture FAC-2026-000042 (SARL Diguiya)",
    );
    expect(buildBillingReminderSubject({ ...base, locale: "en" })).toBe(
      "Reminder — invoice FAC-2026-000042 (SARL Diguiya)",
    );
    const href = buildBillingReminderMailto({ ...base, locale: "fr" });
    expect(href.startsWith("mailto:?subject=")).toBe(true);
    expect(href).toContain(encodeURIComponent("FAC-2026-000042"));
    expect(href).not.toMatch(/^mailto:[^?]/); // pas d'adresse préremplie
  });
});
