import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { fr } from "@/lib/i18n/fr";

const store = vi.hoisted(() => ({
  getSnapshot: vi.fn(),
  listItems: vi.fn(),
  listPhotos: vi.fn(),
  saveSnapshot: vi.fn(),
  deleteSnapshot: vi.fn(),
  setCurrentUser: vi.fn(),
  onChange: vi.fn(),
  offlineSupported: vi.fn(),
  unsentPhotoCount: vi.fn(),
}));
const hooks = vi.hoisted(() => ({ useOfflineSupported: vi.fn(), useOnline: vi.fn() }));
const syncPending = vi.hoisted(() => vi.fn());
const prepareOfflineAction = vi.hoisted(() => vi.fn());

vi.mock("@/lib/offline/store", () => store);
vi.mock("@/lib/offline/hooks", () => hooks);
vi.mock("@/lib/offline/sync", () => ({ syncPending }));
vi.mock("@/lib/actions/offline", () => ({ prepareOfflineAction, syncOfflineItemAction: vi.fn(), syncOfflinePhotoAction: vi.fn() }));

const { DevicePanel } = await import("./device-panel");

const t = fr.offline;
const day = 24 * 3600 * 1000;
const snapshot = (expiresInDays: number) => ({
  version: 1,
  userId: "u1",
  companyId: "c1",
  companyName: "Kankan Négoce",
  currency: "GNF",
  fetchedAt: new Date(Date.now() - day).toISOString(),
  expiresAt: new Date(Date.now() + expiresInDays * day).toISOString(),
  journals: [],
  accounts: [],
  openFiscalYears: [],
  guided: {},
});
const REPORT = { synced: 0, rejected: 0, photosSent: 0, photosRejected: 0, stopped: null };
const pending = { id: "i1", userId: "u1", companyId: "c1", status: "pending", kind: "free", createdAt: "2027-01-02T10:00:00Z", updatedAt: "2027-01-02T10:00:00Z", payload: { journal_id: "j", entry_date: "2027-01-02", label: "Loyer", lines: [] } };

function renderPanel() {
  return render(<DevicePanel companyId="c1" userId="u1" currency="GNF" locale="fr" labels={t} />);
}

beforeEach(() => {
  hooks.useOfflineSupported.mockReturnValue(true);
  hooks.useOnline.mockReturnValue(true);
  store.setCurrentUser.mockResolvedValue(undefined);
  store.getSnapshot.mockResolvedValue(null);
  store.listItems.mockResolvedValue([]);
  store.listPhotos.mockResolvedValue([]);
  store.onChange.mockReturnValue(() => undefined);
  store.saveSnapshot.mockResolvedValue(undefined);
  syncPending.mockResolvedValue(REPORT);
});

afterEach(() => vi.clearAllMocks());

describe("page « Hors connexion » d'un dossier", () => {
  it("avant hydratation puis navigateur non compatible", () => {
    hooks.useOfflineSupported.mockReturnValue(null);
    const { rerender } = renderPanel();
    expect(screen.getByText(t.loading)).toBeInTheDocument();
    hooks.useOfflineSupported.mockReturnValue(false);
    rerender(<DevicePanel companyId="c1" userId="u1" currency="GNF" locale="fr" labels={t} />);
    expect(screen.getByRole("alert")).toHaveTextContent(t.unsupported.trim().slice(0, 20));
    expect(store.setCurrentUser).not.toHaveBeenCalled();
  });

  it("appareil non préparé : préparation réussie enregistrée chiffrée sur l'appareil", async () => {
    const prepared = snapshot(7);
    prepareOfflineAction.mockResolvedValue({ status: "success", data: { snapshot: prepared } });
    renderPanel();
    await waitFor(() => expect(store.getSnapshot).toHaveBeenCalledWith("u1", "c1"));
    expect(screen.getByTestId("etat-appareil")).toHaveTextContent(t.notPrepared);
    expect(screen.queryByRole("link", { name: t.open })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: t.prepare }));
    await waitFor(() => expect(store.saveSnapshot).toHaveBeenCalledWith(prepared));
    expect(prepareOfflineAction).toHaveBeenCalledWith("c1");
  });

  it("préparation refusée (droits ou module) : message affiché, rien d'enregistré", async () => {
    prepareOfflineAction.mockResolvedValue({ status: "error", message: t.moduleDisabled });
    renderPanel();
    fireEvent.click(await screen.findByRole("button", { name: t.prepare }));
    expect(await screen.findByText(t.moduleDisabled)).toBeInTheDocument();
    expect(store.saveSnapshot).not.toHaveBeenCalled();
  });

  it("appareil prêt : lien vers la saisie (navigation complète) et retrait possible", async () => {
    store.getSnapshot.mockResolvedValue(snapshot(5));
    renderPanel();
    expect(await screen.findByRole("link", { name: t.open })).toHaveAttribute("href", "/hors-connexion/saisie?dossier=c1");
    expect(screen.getByTestId("etat-appareil")).toHaveTextContent("Appareil prêt");
    expect(screen.getByRole("button", { name: t.update })).toBeEnabled();
    fireEvent.click(screen.getByRole("button", { name: t.remove }));
    expect(store.deleteSnapshot).toHaveBeenCalledWith("u1", "c1");
  });

  it("données expirées : plus de lien de saisie ; hors ligne, préparation impossible", async () => {
    hooks.useOnline.mockReturnValue(false);
    store.getSnapshot.mockResolvedValue(snapshot(-1));
    renderPanel();
    await waitFor(() => expect(screen.getByTestId("etat-appareil")).toHaveTextContent("ont expiré"));
    expect(screen.queryByRole("link", { name: t.open })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: t.update })).toBeDisabled();
  });

  it("synchronisation : bilan complet, en erreur si refus ou session expirée", async () => {
    store.listItems.mockResolvedValue([pending]);
    syncPending.mockResolvedValue({ synced: 1, rejected: 1, photosSent: 2, photosRejected: 1, stopped: "auth" });
    renderPanel();
    fireEvent.click(await screen.findByRole("button", { name: t.sync }));
    const bilan = await screen.findByText(/Synchronisation terminée : 1 brouillon/);
    for (const part of ["1 saisie(s) refusée(s)", "2 photo(s) jointe(s)", "1 photo(s) refusée(s)", t.needLogin]) {
      expect(bilan).toHaveTextContent(part);
    }
  });

  it("synchronisation interrompue par le réseau : invitation à réessayer", async () => {
    store.listItems.mockResolvedValue([pending]);
    syncPending.mockResolvedValue({ ...REPORT, stopped: "offline" });
    renderPanel();
    fireEvent.click(await screen.findByRole("button", { name: t.sync }));
    expect(await screen.findByText(new RegExp(t.stillOffline.slice(0, 20)))).toBeInTheDocument();
  });
});
