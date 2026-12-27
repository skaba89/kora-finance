import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { fr } from "@/lib/i18n/fr";
import { form, IDLE, stubApi } from "@/test/server-actions";

// Magasin de cookies observable : on vérifie ce que la Server Action pose et efface.
const jar = vi.hoisted(() => ({
  values: new Map<string, string>(),
  set: [] as { name: string; value: string; options: Record<string, unknown> }[],
  deleted: [] as string[],
}));

vi.mock("next/headers", () => ({
  cookies: async () => ({
    get: (name: string) => (jar.values.has(name) ? { name, value: jar.values.get(name) } : undefined),
    set: (name: string, value: string, options: Record<string, unknown>) => {
      jar.values.set(name, value);
      jar.set.push({ name, value, options });
    },
    delete: (name: string) => {
      jar.values.delete(name);
      jar.deleted.push(name);
    },
  }),
  headers: async () => new Headers(),
}));
vi.mock("next/cache", () => ({ refresh: vi.fn(), revalidatePath: vi.fn() }));
vi.mock("next/navigation", () => ({
  redirect: (url: string) => {
    throw new Error(`redirection:${url}`);
  },
}));

const auth = await import("./auth");
const tokens = { status: "authenticated", access_token: "at-1", refresh_token: "rt-1", expires_in: 900 };

beforeEach(() => {
  jar.values.clear();
  jar.set.length = 0;
  jar.deleted.length = 0;
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("connexion", () => {
  it("session posée en cookies httpOnly, retour vers une page interne", async () => {
    const sent = stubApi(() => ({ status: 200, body: tokens }));
    await expect(
      auth.loginAction(IDLE, form({ email: "a@exemple.test", password: " mot de passe ", suivant: "/dossiers/c1" })),
    ).rejects.toThrow("redirection:/dossiers/c1");
    // Le mot de passe est transmis tel quel (espaces compris), jamais rogné.
    expect(sent[0]).toEqual({
      method: "POST",
      path: "/api/v1/auth/login",
      body: { email: "a@exemple.test", password: " mot de passe " },
    });
    expect(jar.set.map((c) => [c.name, c.value, c.options.httpOnly, c.options.maxAge])).toEqual([
      ["kora_at", "at-1", true, 900],
      ["kora_rt", "rt-1", true, 30 * 24 * 3600],
    ]);
    expect(jar.deleted).toEqual(["kora_mfa"]);
  });

  it.each([["https://pirate.test"], ["//pirate.test"], ["/\\pirate"]])("page de retour externe %s ignorée", async (suivant) => {
    stubApi(() => ({ status: 200, body: tokens }));
    await expect(auth.loginAction(IDLE, form({ suivant }))).rejects.toThrow("redirection:/dossiers");
  });

  it("second facteur exigé : jeton MFA seul, aucune session", async () => {
    stubApi(() => ({ status: 200, body: { status: "mfa_required", mfa_token: "mfa-1", expires_in: 300 } }));
    await expect(auth.loginAction(IDLE, form({ suivant: "/dossiers/c1" }))).rejects.toThrow(
      "redirection:/connexion/verification?suivant=%2Fdossiers%2Fc1",
    );
    expect(jar.set.map((c) => c.name)).toEqual(["kora_mfa"]);
  });

  it("identifiants refusés : message de l'API, aucun cookie", async () => {
    stubApi(() => ({ status: 401, body: { detail: "Identifiants invalides." } }));
    expect(await auth.loginAction(IDLE, form({}))).toEqual({ status: "error", message: "Identifiants invalides.", errors: [] });
    expect(jar.set).toEqual([]);
  });

  it("vérification 2FA : jeton expiré refusé sans appel ; sinon session posée", async () => {
    const sent = stubApi(() => ({ status: 200, body: tokens }));
    expect(await auth.verifyMfaAction(IDLE, form({ code: "123456" }))).toEqual({ status: "error", message: fr.auth.mfaExpired });
    expect(sent).toEqual([]);
    jar.values.set("kora_mfa", "mfa-1");
    await expect(auth.verifyMfaAction(IDLE, form({ code: "123456", suivant: "/parametres" }))).rejects.toThrow("redirection:/parametres");
    expect(sent[0]?.body).toEqual({ mfa_token: "mfa-1", code: "123456" });
    expect(jar.values.get("kora_at")).toBe("at-1");
    expect(jar.values.has("kora_mfa")).toBe(false);
  });
});

describe("compte", () => {
  it("inscription : langue inconnue ramenée au français", async () => {
    const sent = stubApi(() => ({ status: 201, body: {} }));
    await expect(auth.registerAction(IDLE, form({ email: "a@exemple.test", password: "x", full_name: "A", locale: "de" }))).rejects.toThrow(
      "redirection:/connexion?inscrit=1",
    );
    expect((sent[0]?.body as { locale: string }).locale).toBe("fr");
  });

  it("déconnexion : jeton de renouvellement révoqué, cookies effacés même si l'API échoue", async () => {
    jar.values.set("kora_rt", "rt-1");
    const sent = stubApi(() => ({ status: 204 }));
    await expect(auth.logoutAction()).rejects.toThrow("redirection:/connexion?deconnecte=1");
    expect(sent[0]).toEqual({ method: "POST", path: "/api/v1/auth/logout", body: { refresh_token: "rt-1" } });
    expect(jar.deleted).toEqual(["kora_at", "kora_rt"]);

    jar.values.set("kora_rt", "rt-2");
    jar.deleted.length = 0;
    vi.stubGlobal("fetch", vi.fn(async () => Promise.reject(new Error("réseau coupé"))));
    const log = vi.spyOn(console, "error").mockImplementation(() => undefined);
    await expect(auth.logoutAction()).rejects.toThrow("redirection:/connexion?deconnecte=1");
    expect(jar.deleted).toEqual(["kora_at", "kora_rt"]);
    expect(log).toHaveBeenCalledOnce();
    log.mockRestore();
  });

  it("déconnexion partout : exige la session", async () => {
    jar.values.set("kora_at", "at-1");
    const sent = stubApi(() => ({ status: 204 }));
    await expect(auth.logoutEverywhereAction()).rejects.toThrow("redirection:/connexion?deconnecte=1");
    expect(sent[0]?.path).toBe("/api/v1/auth/logout-everywhere");
    expect(jar.deleted).toEqual(["kora_at", "kora_rt"]);
  });

  it("sans session : renvoi vers la connexion avant tout appel", async () => {
    const sent = stubApi();
    await expect(auth.resendVerificationAction(IDLE)).rejects.toThrow("redirection:/connexion");
    expect(sent).toEqual([]);
  });

  it("langue : cookie lisible par le navigateur seulement si la langue existe", async () => {
    await expect(auth.setLocaleAction(form({ locale: "en", retour: "/dossiers" }))).rejects.toThrow("redirection:/dossiers");
    await expect(auth.setLocaleAction(form({ locale: "xx", retour: "//pirate" }))).rejects.toThrow("redirection:/dossiers");
    expect(jar.set.map((c) => [c.name, c.value, c.options.httpOnly])).toEqual([["kora_locale", "en", false]]);
  });

  it("mot de passe oublié et vérification d'adresse : messages de succès", async () => {
    stubApi(() => ({ status: 202, body: {} }));
    expect(await auth.forgotPasswordAction(IDLE, form({ email: "a@exemple.test" }))).toEqual({ status: "success", message: fr.auth.forgotSent });
    expect(await auth.verifyEmailAction(IDLE, form({ token: "t" }))).toEqual({ status: "success", message: fr.auth.emailVerified });
    jar.values.set("kora_at", "at-1");
    expect(await auth.resendVerificationAction(IDLE)).toEqual({ status: "success", message: fr.auth.verificationSent });
  });

  it("réinitialisation : confirmation différente refusée ; sinon sessions locales fermées", async () => {
    const sent = stubApi(() => ({ status: 204 }));
    expect(await auth.resetPasswordAction(IDLE, form({ token: "t", password: "a", password_confirm: "b" }))).toEqual({
      status: "error",
      message: fr.auth.passwordMismatch,
    });
    expect(sent).toEqual([]);
    await expect(auth.resetPasswordAction(IDLE, form({ token: "t", password: "Nouveau-2027", password_confirm: "Nouveau-2027" }))).rejects.toThrow(
      "redirection:/connexion?reinitialise=1",
    );
    expect(sent[0]?.body).toEqual({ token: "t", new_password: "Nouveau-2027" });
    expect(jar.deleted).toEqual(["kora_at", "kora_rt"]);
  });
});

describe("invitations", () => {
  it("acceptation sans compte : session posée, ouverture du dossier", async () => {
    stubApi(() => ({ status: 200, body: { ...tokens, company_id: "c7" } }));
    await expect(auth.acceptInvitationAction(IDLE, form({ token: "t", full_name: "B", password: "p" }))).rejects.toThrow("redirection:/dossiers/c7");
    expect(jar.values.get("kora_rt")).toBe("rt-1");
  });

  it("rejoindre avec un compte existant ; jeton invalide rendu", async () => {
    jar.values.set("kora_at", "at-1");
    stubApi(() => ({ status: 200, body: { company_id: "c8" } }));
    await expect(auth.joinInvitationAction(IDLE, form({ token: "t" }))).rejects.toThrow("redirection:/dossiers/c8");
    stubApi(() => ({ status: 404, body: { detail: "Invitation expirée." } }));
    expect(await auth.joinInvitationAction(IDLE, form({ token: "t" }))).toEqual({ status: "error", message: "Invitation expirée.", errors: [] });
    expect(await auth.acceptInvitationAction(IDLE, form({ token: "t" }))).toEqual({ status: "error", message: "Invitation expirée.", errors: [] });
  });
});
