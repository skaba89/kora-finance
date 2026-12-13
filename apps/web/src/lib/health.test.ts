import { describe, expect, it, vi } from "vitest";

import { isProbe, relayHealth } from "./health";

const json = (status: number, body: unknown) =>
  vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status })) as unknown as typeof fetch;

describe("relais des sondes de santé", () => {
  it("n'accepte que live et ready", () => {
    expect(isProbe("ready")).toBe(true);
    expect(isProbe("live")).toBe(true);
    expect(isProbe("metrics")).toBe(false);
    expect(isProbe("../api")).toBe(false);
  });

  it("relaie un état sain sans détail", async () => {
    const fetchImpl = json(200, { status: "ok", database: "ok", redis: "ok" });
    const relay = await relayHealth("ready", "http://api:8000/", fetchImpl);
    expect(relay).toEqual({ status: 200, body: { status: "ok" } });
    expect(fetchImpl).toHaveBeenCalledWith("http://api:8000/health/ready", expect.anything());
  });

  it("échoue (503) si une dépendance est en erreur", async () => {
    const relay = await relayHealth("ready", "http://api:8000", json(503, { status: "erreur", database: "erreur" }));
    expect(relay).toEqual({ status: 503, body: { status: "erreur" } });
  });

  it("échoue (503) si l'API est injoignable ou répond autre chose que du JSON", async () => {
    const down = vi.fn().mockRejectedValue(new TypeError("fetch failed")) as unknown as typeof fetch;
    expect((await relayHealth("ready", "http://api:8000", down)).status).toBe(503);
    const html = vi.fn().mockResolvedValue(new Response("<html>", { status: 200 })) as unknown as typeof fetch;
    expect((await relayHealth("ready", "http://api:8000", html)).status).toBe(503);
  });

  it("échoue (503) sans adresse interne configurée", async () => {
    expect((await relayHealth("ready", undefined, json(200, { status: "ok" }))).status).toBe(503);
  });
});
