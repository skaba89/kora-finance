import { expect, test } from "@playwright/test";

/**
 * KF-12 : la sonde externe `deploy/vps/probe.sh` interroge `https://<domaine>/health/ready`.
 * En mode « proxy commun », tout le domaine arrive au serveur web : il doit relayer le
 * statut de l'API (sans session, sans redirection vers la connexion, sans détail).
 */
test("les sondes de santé sont servies sans session et ne relaient qu'un statut", async ({ request }) => {
  for (const probe of ["live", "ready"]) {
    const response = await request.get(`/health/${probe}`, { maxRedirects: 0 });
    expect(response.status(), probe).toBe(200);
    expect(await response.json()).toEqual({ status: "ok" });
    expect(response.headers()["cache-control"]).toContain("no-store");
  }
  const unknown = await request.get("/health/metrics", { maxRedirects: 0 });
  expect(unknown.status()).toBe(404);
});
