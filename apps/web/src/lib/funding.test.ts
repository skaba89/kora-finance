import { describe, expect, it } from "vitest";

import { formatBytes, isFundingKind, linkStatus, parseLinkDays, shareTokenFromHash, shareUrl } from "./funding";

const token = "Ab3_-".repeat(9);

describe("lien de consultation du dossier de financement", () => {
  it("place le jeton dans le fragment, jamais dans la requête", () => {
    const url = shareUrl("https://kora.example/", token);
    expect(url).toBe(`https://kora.example/partage#jeton=${token}`);
    expect(new URL(url).search).toBe("");
  });

  it("lit le jeton du fragment et refuse les formes douteuses", () => {
    expect(shareTokenFromHash(`#jeton=${token}`)).toBe(token);
    expect(shareTokenFromHash(`jeton=${token}`)).toBe(token);
    expect(shareTokenFromHash("")).toBeNull();
    expect(shareTokenFromHash("#jeton=court")).toBeNull();
    expect(shareTokenFromHash(`#jeton=${token}&jeton=${token}`)).toBeNull();
    expect(shareTokenFromHash(`#jeton=${token}%3Cscript%3E`)).toBeNull();
  });

  it("borne la durée du lien comme l'API", () => {
    expect(parseLinkDays("30")).toBe(30);
    expect(parseLinkDays("1")).toBe(1);
    expect(parseLinkDays("90")).toBe(90);
    expect(parseLinkDays("0")).toBeNull();
    expect(parseLinkDays("91")).toBeNull();
    expect(parseLinkDays("3.5")).toBeNull();
    expect(parseLinkDays("")).toBeNull();
  });

  it("distingue lien actif, expiré et révoqué", () => {
    const now = new Date("2026-12-15T10:00:00Z");
    expect(linkStatus({ expires_at: "2026-12-16T10:00:00Z", revoked_at: null }, now)).toBe("active");
    expect(linkStatus({ expires_at: "2026-12-15T10:00:00Z", revoked_at: null }, now)).toBe("expired");
    expect(linkStatus({ expires_at: "2026-12-16T10:00:00Z", revoked_at: "2026-12-15T09:00:00Z" }, now)).toBe("revoked");
  });

  it("reconnaît les quatre documents et formate les tailles", () => {
    expect(isFundingKind("tft")).toBe(true);
    expect(isFundingKind("bilan")).toBe(false);
    expect(formatBytes(2048, "fr")).toBe("2 Ko");
    expect(formatBytes(3 * 1024 * 1024, "en")).toBe("3 MB");
    expect(formatBytes(10, "fr")).toBe("1 Ko");
  });
});
