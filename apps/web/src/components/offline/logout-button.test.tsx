import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const store = vi.hoisted(() => ({ offlineSupported: vi.fn(), purgeUser: vi.fn(), unsentPhotoCount: vi.fn(), unsyncedCount: vi.fn() }));
vi.mock("@/lib/offline/store", () => store);

const { LogoutButton } = await import("./logout-button");

let submitted = 0;
beforeEach(() => {
  submitted = 0;
  store.offlineSupported.mockReturnValue(true);
  store.unsyncedCount.mockResolvedValue(0);
  store.unsentPhotoCount.mockResolvedValue(0);
  store.purgeUser.mockResolvedValue(undefined);
  vi.spyOn(HTMLFormElement.prototype, "requestSubmit").mockImplementation(() => {
    submitted += 1;
  });
});

afterEach(() => vi.restoreAllMocks());

function renderButton() {
  render(
    <LogoutButton action={async () => undefined} userId="u1" label="Se déconnecter" confirmTemplate="{n} saisie(s) non envoyée(s)" photosTemplate="{n} photo(s) non envoyée(s)" />,
  );
  fireEvent.submit(screen.getByRole("button", { name: "Se déconnecter" }).closest("form")!);
}

describe("déconnexion et effacement des données de l'appareil", () => {
  it("rien en attente : données effacées puis déconnexion, sans question", async () => {
    const confirm = vi.spyOn(window, "confirm");
    renderButton();
    await waitFor(() => expect(submitted).toBe(1));
    expect(store.purgeUser).toHaveBeenCalledWith("u1");
    expect(confirm).not.toHaveBeenCalled();
  });

  it("saisies non envoyées : la personne peut renoncer, rien n'est effacé", async () => {
    store.unsyncedCount.mockResolvedValue(2);
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    renderButton();
    await waitFor(() => expect(confirm).toHaveBeenCalledWith("2 saisie(s) non envoyée(s)"));
    expect(store.purgeUser).not.toHaveBeenCalled();
    expect(submitted).toBe(0);
  });

  it("photos non envoyées et confirmation : effacement puis déconnexion", async () => {
    store.unsentPhotoCount.mockResolvedValue(3);
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);
    renderButton();
    await waitFor(() => expect(submitted).toBe(1));
    expect(confirm).toHaveBeenCalledWith("3 photo(s) non envoyée(s)");
    expect(store.purgeUser).toHaveBeenCalled();
  });

  it("stockage illisible : la déconnexion n'est pas bloquée", async () => {
    store.unsyncedCount.mockRejectedValue(new Error("IndexedDB"));
    const error = vi.spyOn(console, "error").mockImplementation(() => undefined);
    renderButton();
    await waitFor(() => expect(submitted).toBe(1));
    expect(error).toHaveBeenCalled();
  });

  it("navigateur sans stockage hors connexion : déconnexion directe", () => {
    store.offlineSupported.mockReturnValue(false);
    renderButton();
    expect(store.unsyncedCount).not.toHaveBeenCalled();
  });
});
