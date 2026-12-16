// @vitest-environment node
import { describe, expect, it } from "vitest";

import { newKey, seal, sealBytes, unseal, unsealBytes } from "./crypto";

describe("chiffrement de l'appareil", () => {
  it("restitue la valeur avec la bonne clé et le bon identifiant", async () => {
    const key = await newKey();
    const sealed = await seal(key, "queue:u:1", { montant: "1500000" });
    expect(new TextDecoder().decode(sealed.data)).not.toContain("1500000");
    await expect(unseal(key, "queue:u:1", sealed)).resolves.toEqual({ montant: "1500000" });
  });

  it("refuse un enregistrement déplacé sous un autre identifiant ou une autre clé", async () => {
    const key = await newKey();
    const sealed = await seal(key, "queue:u:1", { montant: "1" });
    await expect(unseal(key, "queue:u:2", sealed)).rejects.toThrow();
    await expect(unseal(await newKey(), "queue:u:1", sealed)).rejects.toThrow();
  });

  it("chiffre une photo octet pour octet, liée à son identifiant", async () => {
    const key = await newKey();
    const photo = new Uint8Array([0x89, 0x50, 0x4e, 0x47, 1, 2, 3]);
    const sealed = await sealBytes(key, "photo:u:a:1", photo.buffer);
    expect(new Uint8Array(sealed.data)).not.toEqual(photo);
    expect(new Uint8Array(await unsealBytes(key, "photo:u:a:1", sealed))).toEqual(photo);
    await expect(unsealBytes(key, "photo:u:a:2", sealed)).rejects.toThrow();
  });

  it("génère une clé non exportable", async () => {
    const key = await newKey();
    expect(key.extractable).toBe(false);
    await expect(crypto.subtle.exportKey("raw", key)).rejects.toThrow();
  });
});
