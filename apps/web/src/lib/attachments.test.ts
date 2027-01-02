import { afterEach, describe, expect, it, vi } from "vitest";

import { fitWithin, formatSize, shouldShrink, shrinkImage, shrunkName } from "./attachments";

describe("pièces justificatives", () => {
  it("réduit les dimensions en gardant les proportions", () => {
    expect(fitWithin(4000, 3000, 2000)).toEqual({ width: 2000, height: 1500 });
    expect(fitWithin(3000, 4000, 2000)).toEqual({ width: 1500, height: 2000 });
    expect(fitWithin(1200, 800, 2000)).toEqual({ width: 1200, height: 800 });
    expect(fitWithin(10000, 3, 2000)).toEqual({ width: 2000, height: 1 });
  });

  it("ne réduit que les images lourdes", () => {
    expect(shouldShrink({ type: "image/jpeg", size: 4_000_000 })).toBe(true);
    expect(shouldShrink({ type: "image/png", size: 100_000 })).toBe(false);
    expect(shouldShrink({ type: "application/pdf", size: 9_000_000 })).toBe(false);
  });

  it("renomme le fichier réduit en .jpg", () => {
    expect(shrunkName("IMG_2034.HEIC")).toBe("IMG_2034.jpg");
    expect(shrunkName("reçu caisse.png")).toBe("reçu caisse.jpg");
    expect(shrunkName("sans-extension")).toBe("sans-extension.jpg");
    expect(shrunkName(".png")).toBe("photo.jpg");
  });

  it("affiche les tailles en unités françaises", () => {
    expect(formatSize(512, "fr")).toBe("512 o");
    expect(formatSize(300 * 1024, "fr")).toBe("300 Ko");
    expect(formatSize(2.5 * 1024 * 1024, "fr")).toBe("2,5 Mo");
    expect(formatSize(2.5 * 1024 * 1024, "en")).toBe("2.5 MB");
  });
});

describe("réduction d'une photo avant envoi (3G)", () => {
  const big = (type = "image/png") => new File([new Uint8Array(900 * 1024)], "facture.png", { type, lastModified: 42 });
  const canvasStub = (blobSize: number | null) => {
    const context = { fillStyle: "", fillRect: vi.fn(), drawImage: vi.fn() };
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(context as never);
    vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementation((callback) =>
      callback(blobSize === null ? null : new Blob([new Uint8Array(blobSize)], { type: "image/jpeg" })),
    );
    return context;
  };
  const bitmap = { width: 4000, height: 3000, close: vi.fn() };

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("petite image ou PDF : envoyés tels quels, sans décodage", async () => {
    const decode = vi.fn();
    vi.stubGlobal("createImageBitmap", decode);
    const small = new File([new Uint8Array(10)], "recu.jpg", { type: "image/jpeg" });
    expect(await shrinkImage(small)).toBe(small);
    const pdf = big("application/pdf");
    expect(await shrinkImage(pdf)).toBe(pdf);
    expect(decode).not.toHaveBeenCalled();
  });

  it("grande photo : redimensionnée sur fond blanc en JPEG, nom en .jpg", async () => {
    vi.stubGlobal("createImageBitmap", vi.fn().mockResolvedValue(bitmap));
    const context = canvasStub(300 * 1024);
    const result = await shrinkImage(big());
    expect([result.name, result.type, result.size, result.lastModified]).toEqual(["facture.jpg", "image/jpeg", 300 * 1024, 42]);
    expect(context.fillStyle).toBe("#ffffff");
    expect(context.drawImage).toHaveBeenCalledWith(bitmap, 0, 0, 2000, 1500);
    expect(bitmap.close).toHaveBeenCalled();
  });

  it("résultat plus lourd, encodage ou décodage impossibles : fichier d'origine", async () => {
    const original = big();
    vi.stubGlobal("createImageBitmap", vi.fn().mockResolvedValue(bitmap));
    canvasStub(2 * 1024 * 1024);
    expect(await shrinkImage(original)).toBe(original);
    canvasStub(null);
    expect(await shrinkImage(original)).toBe(original);
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null);
    expect(await shrinkImage(original)).toBe(original);
    vi.stubGlobal("createImageBitmap", vi.fn().mockRejectedValue(new Error("HEIC")));
    expect(await shrinkImage(original)).toBe(original);
  });
});
