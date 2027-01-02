import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ActionState } from "@/lib/actions/state";
import { fr } from "@/lib/i18n/fr";

type Action = (state: ActionState, data: FormData) => Promise<ActionState>;

const store = vi.hoisted(() => ({
  currentUser: vi.fn(),
  listSnapshots: vi.fn(),
  getItem: vi.fn(),
  listItems: vi.fn(),
  listPhotos: vi.fn(),
  onChange: vi.fn(),
  putItem: vi.fn(),
  putPhoto: vi.fn(),
}));
const hooks = vi.hoisted(() => ({ useOfflineSupported: vi.fn(), useOnline: vi.fn() }));
const captured = vi.hoisted(() => ({
  free: null as null | { action: Action; initial?: unknown },
  guided: null as null | { action: Action; initial?: unknown },
  photos: null as null | ((files: File[]) => void),
}));
const guidedChoices = vi.hoisted(() => vi.fn());

vi.mock("@/lib/offline/store", () => store);
vi.mock("@/lib/offline/hooks", () => hooks);
vi.mock("@/components/ledger/entry-editor", () => ({
  EntryEditor: (props: { action: Action; initial?: unknown }) => {
    captured.free = props;
    return <p>éditeur libre</p>;
  },
}));
vi.mock("@/components/guided/guided-form", () => ({
  GuidedForm: (props: { action: Action; initial?: unknown }) => {
    captured.guided = props;
    return <p>formulaire guidé</p>;
  },
}));
vi.mock("@/components/guided/options", async (original) => ({
  ...(await original<typeof import("@/components/guided/options")>()),
  guidedChoices,
}));
vi.mock("./photo-picker", () => ({
  PhotoPicker: (props: { onChange: (files: File[]) => void }) => {
    captured.photos = props.onChange;
    return null;
  },
}));

const { OfflineEntry } = await import("./offline-entry");

const t = fr.offline;
const ID = "11111111-1111-4111-8111-111111111111";
const JOURNAL = "22222222-2222-4222-8222-222222222222";
const ACCOUNT = "33333333-3333-4333-8333-333333333333";
const day = 24 * 3600 * 1000;
const snapshot = (companyId: string, companyName: string, expiresInDays = 5) => ({
  version: 1,
  userId: "u1",
  companyId,
  companyName,
  currency: "GNF",
  fetchedAt: new Date().toISOString(),
  expiresAt: new Date(Date.now() + expiresInDays * day).toISOString(),
  journals: [],
  accounts: [],
  openFiscalYears: [{ start_date: "2027-01-01", end_date: "2027-12-31" }],
  guided: { operations: [] },
});
const entry = (date = "2027-01-02") => ({
  journal_id: JOURNAL,
  entry_date: date,
  label: "Loyer",
  reference: null,
  lines: [
    { account_id: ACCOUNT, debit: "6000000", credit: "0", label: null },
    { account_id: ACCOUNT, debit: "0", credit: "6000000", label: null },
  ],
});
const IDLE: ActionState = { status: "idle" };

function renderEntry() {
  return render(<OfflineEntry labels={t} guidedLabels={fr.guided} editorLabels={{} as never} locale="fr" />);
}

beforeEach(() => {
  hooks.useOfflineSupported.mockReturnValue(true);
  hooks.useOnline.mockReturnValue(false);
  store.currentUser.mockResolvedValue("u1");
  store.listSnapshots.mockResolvedValue([snapshot("c2", "Siguiri Mines"), snapshot("c1", "Kankan Négoce"), snapshot("c3", "Expiré", -1)]);
  store.getItem.mockResolvedValue(null);
  store.listItems.mockResolvedValue([]);
  store.listPhotos.mockResolvedValue([]);
  store.onChange.mockReturnValue(() => undefined);
  store.putItem.mockResolvedValue(undefined);
  store.putPhoto.mockResolvedValue(undefined);
  guidedChoices.mockReturnValue({ labels: {}, natures: [], treasury: [], target: [], parties: [], vat: [] });
  window.history.replaceState(null, "", "/hors-connexion/saisie");
});

afterEach(() => {
  vi.clearAllMocks();
  captured.free = null;
  captured.guided = null;
  captured.photos = null;
});

describe("saisie hors connexion", () => {
  it("navigateur non compatible, ou aucun dossier préparé encore valable", async () => {
    hooks.useOfflineSupported.mockReturnValue(false);
    const { unmount } = renderEntry();
    expect(screen.getByRole("alert")).toHaveTextContent(t.unsupported.trim().slice(0, 20));
    unmount();
    hooks.useOfflineSupported.mockReturnValue(true);
    store.listSnapshots.mockResolvedValue([snapshot("c3", "Expiré", -1)]);
    renderEntry();
    expect(await screen.findByRole("alert")).toHaveTextContent(t.noCompany.trim().slice(0, 20));
  });

  it("sans utilisateur retenu ou lecture impossible : aucun dossier proposé", async () => {
    store.currentUser.mockRejectedValue(new Error("IndexedDB"));
    const error = vi.spyOn(console, "error").mockImplementation(() => undefined);
    renderEntry();
    expect(await screen.findByRole("alert")).toHaveTextContent(t.noCompany.trim().slice(0, 20));
    error.mockRestore();
  });

  it("dossiers valables triés par nom ; saisie libre rangée en attente sur l'appareil", async () => {
    renderEntry();
    const dossier = await screen.findByRole("combobox", { name: t.company });
    expect([...(dossier as HTMLSelectElement).options].map((o) => o.text)).toEqual(["Kankan Négoce", "Siguiri Mines"]);
    expect(screen.getByText(t.draftOnly)).toBeInTheDocument();
    await waitFor(() => expect(store.listItems).toHaveBeenCalledWith("u1", "c1"));
    const data = new FormData();
    data.set("payload", JSON.stringify(entry()));
    data.set("client_id", ID);
    let result: ActionState = IDLE;
    await act(async () => {
      result = await captured.free!.action(IDLE, data);
    });
    expect(result).toEqual({ status: "success" });
    expect(store.putItem).toHaveBeenCalledWith(expect.objectContaining({ id: ID, userId: "u1", companyId: "c1", kind: "free", status: "pending" }));
    expect(screen.getByText(t.savedLocal)).toBeInTheDocument();
  });

  it("saisie illisible ou identifiant invalide refusés ; date hors exercice signalée ; photos rangées", async () => {
    renderEntry();
    await screen.findByRole("combobox", { name: t.company });
    const bad = new FormData();
    bad.set("payload", "{");
    expect(await captured.free!.action(IDLE, bad)).toEqual({ status: "error", message: t.invalidItem });
    const noId = new FormData();
    noId.set("payload", JSON.stringify(entry()));
    expect(await captured.free!.action(IDLE, noId)).toEqual({ status: "error", message: t.invalidItem });
    act(() => captured.photos!([new File([new Uint8Array([1, 2])], "recu.jpg", { type: "image/jpeg" })]));
    const late = new FormData();
    late.set("payload", JSON.stringify(entry("2026-06-30")));
    late.set("client_id", ID);
    await act(async () => {
      await captured.free!.action(IDLE, late);
    });
    expect(store.putPhoto).toHaveBeenCalledWith("u1", "c1", ID, expect.any(String), expect.objectContaining({ name: "recu.jpg", type: "image/jpeg", size: 2 }));
    expect(screen.getByText(/1 photo\(s\) enregistrée\(s\)/)).toBeInTheDocument();
    expect(screen.getByText(/n'appartient à aucun exercice ouvert/)).toBeInTheDocument();
  });

  it("saisie guidée : opération choisie, montant et date contrôlés avant rangement", async () => {
    renderEntry();
    fireEvent.change(await screen.findByRole("combobox", { name: t.mode }), { target: { value: "guided" } });
    fireEvent.change(screen.getByRole("combobox", { name: t.operation }), { target: { value: "ACHAT_COMPTANT" } });
    expect(screen.getByText(t.vatAtSync)).toBeInTheDocument();
    const data = new FormData();
    data.set("client_id", ID);
    data.set("amount", "0");
    expect(await captured.guided!.action(IDLE, data)).toEqual({ status: "error", message: fr.guided.invalidAmount });
    data.set("amount", "250000");
    data.set("entry_date", "2027-13");
    expect(await captured.guided!.action(IDLE, data)).toEqual({ status: "error", message: fr.guided.invalidDate });
    data.set("entry_date", "2027-01-02");
    await act(async () => {
      await captured.guided!.action(IDLE, data);
    });
    expect(store.putItem).toHaveBeenCalledWith(expect.objectContaining({ kind: "guided", payload: expect.objectContaining({ operation: "ACHAT_COMPTANT", amount: "250000" }) }));
  });

  it("compte manquant pour l'opération : message au lieu du formulaire", async () => {
    guidedChoices.mockReturnValue({ missing: "un compte de trésorerie" });
    renderEntry();
    fireEvent.change(await screen.findByRole("combobox", { name: t.mode }), { target: { value: "guided" } });
    expect(screen.getByRole("alert")).toHaveTextContent("un compte de trésorerie");
  });

  it("correction d'une saisie refusée : dossier verrouillé, motif affiché, reprise puis fin de correction", async () => {
    const rejected = { id: ID, userId: "u1", companyId: "c2", kind: "free", status: "rejected", message: "Compte fermé.", createdAt: "2027-01-01T08:00:00Z", updatedAt: "2027-01-01T08:00:00Z", payload: entry() };
    store.getItem.mockResolvedValue(rejected);
    window.history.replaceState(null, "", `/hors-connexion/saisie?dossier=c2&modifier=${ID}`);
    hooks.useOnline.mockReturnValue(true);
    renderEntry();
    expect(await screen.findByText(t.editing)).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: t.company })).toBeDisabled();
    expect(screen.getByRole("alert")).toHaveTextContent("Compte fermé.");
    expect(screen.getByRole("link", { name: t.goSync })).toHaveAttribute("href", "/dossiers/c2/hors-connexion");
    expect(captured.free?.initial).toMatchObject({ id: ID, journal_id: JOURNAL });
    const data = new FormData();
    data.set("payload", JSON.stringify(entry()));
    data.set("entry_id", ID);
    await act(async () => {
      await captured.free!.action(IDLE, data);
    });
    expect(store.putItem).toHaveBeenCalledWith(expect.objectContaining({ id: ID, createdAt: "2027-01-01T08:00:00Z", status: "pending" }));
    expect(screen.queryByText(t.editing)).not.toBeInTheDocument();
    expect(window.location.search).toBe("");
  });

  it("annuler la correction rend le choix du dossier", async () => {
    store.getItem.mockResolvedValue({ id: ID, userId: "u1", companyId: "c1", kind: "free", status: "pending", createdAt: "x", updatedAt: "x", payload: entry() });
    window.history.replaceState(null, "", `/hors-connexion/saisie?modifier=${ID}`);
    renderEntry();
    fireEvent.click(await screen.findByRole("button", { name: t.cancelEdit }));
    expect(screen.getByRole("combobox", { name: t.company })).toBeEnabled();
  });
});
