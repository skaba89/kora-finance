import { describe, expect, it } from "vitest";

import { exportJobBody, formatSize, hasActiveJob, isBackgroundKind, isDownloadable, isJobId } from "./export-jobs";

const FY = "0b8f8f4e-3c1d-4d2a-9b1e-2f3a4b5c6d7e";
const ACCOUNT = "1c9a8b7d-6e5f-4a3b-8c2d-1e0f9a8b7c6d";

describe("exports préparés (L16b)", () => {
  it("seuls les cinq exports comptables sont préparés par le worker", () => {
    expect(["balance", "grand-livre", "ecritures", "etats-financiers", "tft"].every(isBackgroundKind)).toBe(true);
    expect(isBackgroundKind("budget")).toBe(false);
    expect(isBackgroundKind("balance-agee")).toBe(false);
  });

  it("rafraîchissement tant qu'une préparation est en file ou en cours", () => {
    expect(hasActiveJob([{ status: "succeeded" }, { status: "running" }])).toBe(true);
    expect(hasActiveJob([{ status: "queued" }])).toBe(true);
    expect(hasActiveJob([{ status: "failed" }, { status: "expired" }, { status: "succeeded" }])).toBe(false);
    expect(hasActiveJob([])).toBe(false);
  });

  it("téléchargeable seulement terminé et avant l'expiration", () => {
    const now = new Date("2026-12-17T12:00:00Z");
    expect(isDownloadable({ status: "succeeded", expires_at: "2026-12-18T11:00:00Z" }, now)).toBe(true);
    expect(isDownloadable({ status: "succeeded", expires_at: "2026-12-17T11:59:59Z" }, now)).toBe(false);
    expect(isDownloadable({ status: "expired", expires_at: null }, now)).toBe(false);
    expect(isDownloadable({ status: "running", expires_at: null }, now)).toBe(false);
  });

  it("taille lisible en entiers", () => {
    expect(formatSize(512, false)).toBe("512 o");
    expect(formatSize(1025, false)).toBe("2 Ko");
    expect(formatSize(1024 * 1024 + 1, false)).toBe("1,1 Mo");
    expect(formatSize(5 * 1024 * 1024, true)).toBe("5.0 MB");
  });

  it("corps de la demande validé, compte réservé au grand livre", () => {
    const base = { kind: "balance", format: "xlsx", fiscalYearId: FY, dateFrom: "", dateTo: "", accountId: "" };
    expect(exportJobBody(base)).toEqual({ kind: "balance", file_format: "xlsx", fiscal_year_id: FY });
    expect(exportJobBody({ ...base, dateFrom: "2026-01-01", dateTo: "2026-03-31" })).toEqual({
      kind: "balance",
      file_format: "xlsx",
      fiscal_year_id: FY,
      date_from: "2026-01-01",
      date_to: "2026-03-31",
    });
    expect(exportJobBody({ ...base, kind: "grand-livre", accountId: ACCOUNT })?.account_id).toBe(ACCOUNT);
    expect(exportJobBody({ ...base, accountId: ACCOUNT })).toBeNull();
    expect(exportJobBody({ ...base, kind: "budget" })).toBeNull();
    expect(exportJobBody({ ...base, format: "csv" })).toBeNull();
    expect(exportJobBody({ ...base, fiscalYearId: "x" })).toBeNull();
    expect(exportJobBody({ ...base, dateFrom: "01/01/2026" })).toBeNull();
  });

  it("identifiant de tâche", () => {
    expect(isJobId(FY)).toBe(true);
    expect(isJobId("../x")).toBe(false);
  });
});
