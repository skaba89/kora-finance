import { act, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { fr } from "@/lib/i18n/fr";

const store = vi.hoisted(() => ({
  listItems: vi.fn(),
  unsentPhotoCount: vi.fn(),
  setCurrentUser: vi.fn(),
  offlineSupported: vi.fn(),
  onChange: vi.fn(),
}));
const syncPending = vi.hoisted(() => vi.fn());
const actions = vi.hoisted(() => ({ syncOfflineItemAction: vi.fn(), syncOfflinePhotoAction: vi.fn() }));
const routerRefresh = vi.hoisted(() => vi.fn());
// Le routeur de Next est stable d'un rendu à l'autre : le simulacre aussi.
const router = vi.hoisted(() => ({ refresh: routerRefresh }));

vi.mock("@/lib/offline/store", () => store);
vi.mock("@/lib/offline/sync", () => ({ syncPending }));
vi.mock("@/lib/actions/offline", () => actions);
vi.mock("next/navigation", () => ({ useRouter: () => router }));

const { OfflineSync, sendItem, sendPhoto } = await import("./offline-sync");

const REPORT = { synced: 0, rejected: 0, photosSent: 0, photosRejected: 0, stopped: null };
const item = (status: string, companyId = "c1") => ({ id: `i-${status}`, companyId, status, kind: "free", payload: {} });
let changeListener: (() => void) | null = null;

beforeEach(() => {
  store.offlineSupported.mockReturnValue(true);
  store.setCurrentUser.mockResolvedValue(undefined);
  store.listItems.mockResolvedValue([]);
  store.unsentPhotoCount.mockResolvedValue(0);
  store.onChange.mockImplementation((listener: () => void) => {
    changeListener = listener;
    return () => (changeListener = null);
  });
  syncPending.mockResolvedValue(REPORT);
  sessionStorage.clear();
});

afterEach(() => {
  vi.clearAllMocks();
  changeListener = null;
});

describe("synchronisation des saisies hors connexion", () => {
  it("rien en attente : aucun bandeau ; l'utilisateur de l'appareil est retenu", async () => {
    const { container } = render(<OfflineSync userId="u1" labels={fr.offline} />);
    await waitFor(() => expect(syncPending).toHaveBeenCalledWith("u1", sendItem, sendPhoto));
    expect(store.setCurrentUser).toHaveBeenCalledWith("u1");
    expect(container).toBeEmptyDOMElement();
    expect(routerRefresh).not.toHaveBeenCalled();
  });

  it("saisies en attente, refusées et photos signalées, avec lien vers le dossier", async () => {
    store.listItems.mockResolvedValue([item("synced", "c0"), item("pending", "c2"), item("rejected", "c2")]);
    store.unsentPhotoCount.mockResolvedValue(3);
    render(<OfflineSync userId="u1" labels={fr.offline} />);
    const banner = await screen.findByRole("status");
    expect(banner).toHaveTextContent("1 saisie(s) faite(s) hors connexion en attente");
    expect(banner).toHaveTextContent("1 saisie(s) hors connexion refusée(s)");
    expect(banner).toHaveTextContent("3 photo(s)");
    expect(screen.getByRole("link", { name: fr.offline.bannerLink })).toHaveAttribute("href", "/dossiers/c2/hors-connexion");
  });

  it("envoi réussi : la page est rafraîchie ; retour du réseau relance l'envoi", async () => {
    syncPending.mockResolvedValue({ ...REPORT, synced: 2 });
    render(<OfflineSync userId="u1" labels={fr.offline} />);
    await waitFor(() => expect(routerRefresh).toHaveBeenCalledTimes(1));
    await act(async () => {
      window.dispatchEvent(new Event("online"));
    });
    await waitFor(() => expect(syncPending).toHaveBeenCalledTimes(2));
  });

  it("changement dans la file : compteurs relus sans envoi", async () => {
    render(<OfflineSync userId="u1" labels={fr.offline} />);
    await waitFor(() => expect(syncPending).toHaveBeenCalledTimes(1));
    store.listItems.mockResolvedValue([item("pending")]);
    await act(async () => changeListener?.());
    expect(await screen.findByRole("status")).toHaveTextContent("1 saisie(s)");
    expect(syncPending).toHaveBeenCalledTimes(1);
  });

  it("navigateur sans stockage hors connexion : rien n'est lancé", () => {
    store.offlineSupported.mockReturnValue(false);
    render(<OfflineSync userId="u1" labels={fr.offline} />);
    expect(store.setCurrentUser).not.toHaveBeenCalled();
    expect(syncPending).not.toHaveBeenCalled();
  });

  it("hors ligne : aucun envoi tenté", async () => {
    const onLine = vi.spyOn(navigator, "onLine", "get").mockReturnValue(false);
    render(<OfflineSync userId="u1" labels={fr.offline} />);
    await waitFor(() => expect(store.setCurrentUser).toHaveBeenCalled());
    expect(syncPending).not.toHaveBeenCalled();
    onLine.mockRestore();
  });
});

describe("envois vers le serveur", () => {
  it("saisie : seuls dossier, identifiant, type et contenu sont transmis", async () => {
    await sendItem({ id: "i1", companyId: "c1", kind: "free", payload: { label: "x" }, status: "pending" } as never);
    expect(actions.syncOfflineItemAction).toHaveBeenCalledWith({ companyId: "c1", id: "i1", kind: "free", payload: { label: "x" } });
  });

  it("photo : envoyée comme pièce du brouillon créé, nom et type conservés", async () => {
    await sendPhoto({
      item: { companyId: "c1", entryId: "e1" } as never,
      photo: { name: "recu.jpg", type: "image/jpeg" } as never,
      bytes: new Uint8Array([1, 2, 3]).buffer,
    });
    const sent = actions.syncOfflinePhotoAction.mock.calls[0]?.[0] as FormData;
    expect(sent.get("companyId")).toBe("c1");
    expect(sent.get("entryId")).toBe("e1");
    const file = sent.get("file") as File;
    expect([file.name, file.type, file.size]).toEqual(["recu.jpg", "image/jpeg", 3]);
  });
});
