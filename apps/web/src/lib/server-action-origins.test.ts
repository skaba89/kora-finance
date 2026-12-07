import { describe, expect, it } from "vitest";

import nextConfig from "../../next.config";
import { serverActionAllowedOrigins } from "./server-action-origins";

describe("origines des Server Actions (C12-A)", () => {
  it("n'accepte aucune origine tierce hors aperçu bac à sable", () => {
    expect(serverActionAllowedOrigins({})).toBeUndefined();
    expect(serverActionAllowedOrigins({ KORA_PREVIEW_EMBED: "0" })).toBeUndefined();
    expect(serverActionAllowedOrigins({ KORA_PREVIEW_EMBED: "1" })).toContain("*.space-z.ai");
  });

  it("la configuration chargée sans la variable ne déclare aucune origine tierce", () => {
    expect(process.env.KORA_PREVIEW_EMBED).not.toBe("1");
    expect(nextConfig.experimental?.serverActions?.allowedOrigins).toBeUndefined();
  });
});
