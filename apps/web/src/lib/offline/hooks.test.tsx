import { act, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const offlineSupported = vi.hoisted(() => vi.fn());
vi.mock("./store", () => ({ offlineSupported }));

const { useOfflineSupported, useOnline } = await import("./hooks");

afterEach(() => vi.restoreAllMocks());

describe("état du navigateur pour la saisie hors connexion", () => {
  it("suit la perte et le retour du réseau", () => {
    const onLine = vi.spyOn(navigator, "onLine", "get").mockReturnValue(true);
    const { result } = renderHook(() => useOnline());
    expect(result.current).toBe(true);
    onLine.mockReturnValue(false);
    act(() => window.dispatchEvent(new Event("offline")));
    expect(result.current).toBe(false);
    onLine.mockReturnValue(true);
    act(() => window.dispatchEvent(new Event("online")));
    expect(result.current).toBe(true);
  });

  it("rend la compatibilité du navigateur", () => {
    offlineSupported.mockReturnValue(false);
    expect(renderHook(() => useOfflineSupported()).result.current).toBe(false);
    offlineSupported.mockReturnValue(true);
    expect(renderHook(() => useOfflineSupported()).result.current).toBe(true);
  });
});
