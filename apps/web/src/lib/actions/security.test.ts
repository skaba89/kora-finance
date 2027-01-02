import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { fr } from "@/lib/i18n/fr";
import { form, IDLE, stubApi } from "@/test/server-actions";

const jar = vi.hoisted(() => ({
  set: [] as { name: string; value: string }[],
  deleted: [] as string[],
}));

vi.mock("next/headers", () => ({
  cookies: async () => ({
    get: (name: string) => (name === "kora_at" ? { name, value: "jeton-essai" } : undefined),
    set: (name: string, value: string) => jar.set.push({ name, value }),
    delete: (name: string) => jar.deleted.push(name),
  }),
  headers: async () => new Headers(),
}));
vi.mock("next/cache", () => ({ refresh: vi.fn(), revalidatePath: vi.fn() }));
vi.mock("next/navigation", () => ({
  redirect: (url: string) => {
    throw new Error(`redirection:${url}`);
  },
}));

const security = await import("./security");

beforeEach(() => {
  jar.set.length = 0;
  jar.deleted.length = 0;
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("sécurité du compte", () => {
  it("changement de mot de passe : nouveaux jetons posés pour cette session", async () => {
    const sent = stubApi(() => ({ status: 200, body: { access_token: "at-2", refresh_token: "rt-2", expires_in: 900 } }));
    expect(await security.changePasswordAction(IDLE, form({ current_password: "ancien", new_password: "nouveau-long" }))).toEqual({
      status: "success",
      message: fr.security.passwordChanged,
    });
    expect(sent[0]).toEqual({ method: "POST", path: "/api/v1/auth/password", body: { current_password: "ancien", new_password: "nouveau-long" } });
    expect(jar.set.map((c) => c.value)).toEqual(["at-2", "rt-2"]);
  });

  it("mot de passe actuel refusé : aucun cookie touché", async () => {
    stubApi(() => ({ status: 400, body: { detail: "Mot de passe incorrect.", code: "bad_password" } }));
    expect(await security.changePasswordAction(IDLE, form({}))).toMatchObject({ status: "error", message: "Mot de passe incorrect." });
    expect(jar.set).toEqual([]);
  });

  it("enrôlement 2FA : réauthentification puis activation, données rendues", async () => {
    const sent = stubApi((r) => ({ status: 200, body: r.path.endsWith("setup") ? { secret: "S" } : { recovery_codes: ["a"] } }));
    expect(await security.startMfaSetupAction(IDLE, form({ password: "p" }))).toEqual({ status: "success", data: { secret: "S" } });
    expect(await security.enableMfaAction(IDLE, form({ password: "p", code: " 123456 " }))).toEqual({
      status: "success",
      data: { recovery_codes: ["a"] },
    });
    expect(sent.map((r) => r.body)).toEqual([{ password: "p" }, { password: "p", code: "123456" }]);
  });

  it("erreurs d'enrôlement et de régénération rendues", async () => {
    stubApi(() => ({ status: 400, body: { detail: "Code invalide.", code: "bad_code" } }));
    expect(await security.startMfaSetupAction(IDLE, form({}))).toMatchObject({ status: "error" });
    expect(await security.enableMfaAction(IDLE, form({}))).toMatchObject({ status: "error", message: "Code invalide." });
    expect(await security.regenerateRecoveryCodesAction(IDLE, form({}))).toMatchObject({ status: "error" });
  });

  it("codes de secours régénérés", async () => {
    const sent = stubApi(() => ({ status: 200, body: { recovery_codes: ["x", "y"] } }));
    expect(await security.regenerateRecoveryCodesAction(IDLE, form({ password: "p", code: "1" }))).toEqual({
      status: "success",
      data: { recovery_codes: ["x", "y"] },
    });
    expect(sent[0]?.path).toBe("/api/v1/auth/mfa/recovery-codes");
  });

  it("désactivation : cookies effacés puis retour à la connexion", async () => {
    stubApi(() => ({ status: 204 }));
    await expect(security.disableMfaAction(IDLE, form({ password: "p", code: "1" }))).rejects.toThrow("redirection:/connexion?deconnecte=1");
    expect(jar.deleted).toEqual(["kora_at", "kora_rt"]);
  });

  it("désactivation refusée : la session reste ouverte", async () => {
    stubApi(() => ({ status: 400, body: { detail: "Code invalide.", code: "bad_code" } }));
    expect(await security.disableMfaAction(IDLE, form({}))).toMatchObject({ status: "error" });
    expect(jar.deleted).toEqual([]);
  });
});
