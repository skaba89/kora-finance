import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { ActionState } from "@/lib/actions/state";
import { fr } from "@/lib/i18n/fr";
import { EntryEditor, type EditorEntry } from "./entry-editor";
import { editorLabels } from "./labels";

const accounts = [
  { id: "a521", number: "521100", label: "Banque Ecobank" },
  { id: "a411", number: "411000", label: "Clients" },
  { id: "a701", number: "701000", label: "Ventes de marchandises" },
];
const journals = [
  { id: "jvt", code: "VT", label: "Ventes" },
  { id: "jod", code: "OD", label: "Opérations diverses" },
];
const labels = editorLabels(fr);

function setup(options: { initial?: EditorEntry; canPost?: boolean; reply?: ActionState } = {}) {
  const calls: FormData[] = [];
  const action = vi.fn(async (_: ActionState, data: FormData): Promise<ActionState> => {
    calls.push(data);
    return options.reply ?? { status: "success" };
  });
  render(
    <EntryEditor
      action={action}
      journals={journals}
      accounts={accounts}
      initial={options.initial}
      defaultDate="2027-03-15"
      currency="GNF"
      decimals={0}
      locale="fr"
      canPost={options.canPost ?? true}
      labels={labels}
    />,
  );
  return { action, calls };
}

function line(n: number) {
  return within(screen.getByRole("listitem", { name: `Ligne ${n}` }));
}

function fill(n: number, values: { account?: string; debit?: string; credit?: string; label?: string }) {
  const row = line(n);
  const fields = [
    [values.account, fr.entries.account],
    [values.label, fr.entries.lineLabel],
    [values.debit, fr.entries.debit],
    [values.credit, fr.entries.credit],
  ] as const;
  for (const [value, name] of fields) {
    if (value !== undefined) fireEvent.change(row.getByLabelText(name), { target: { value } });
  }
}

function payload(data: FormData) {
  return JSON.parse(String(data.get("payload")));
}

describe("éditeur d'écriture en partie double", () => {
  it("nouvelle écriture : journal OD par défaut, date du jour proposée, deux lignes vides", () => {
    setup();
    expect(screen.getByLabelText(fr.entries.journal)).toHaveValue("jod");
    expect(screen.getByLabelText(fr.entries.date)).toHaveValue("2027-03-15");
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
  });

  it("totaux en entiers exacts, écart puis « Équilibrée »", () => {
    setup();
    fill(1, { account: "521100 — Banque Ecobank", debit: "9 007 199 254 740 993" });
    expect(screen.getByTestId("ecart")).toHaveTextContent(/9\s007\s199\s254\s740\s993/);
    fill(2, { account: "701000", credit: "9007199254740993" });
    expect(screen.getByTestId("ecart")).toHaveTextContent(fr.entries.balanced);
  });

  it("contrôles avant envoi : compte inconnu, montant invalide, débit et crédit à la fois ; aucun envoi", () => {
    const { action } = setup();
    fill(1, { account: "999999", debit: "100" });
    fill(2, { account: "411000", debit: "12,5" });
    fireEvent.change(screen.getByLabelText(fr.entries.label), { target: { value: "Vente" } });
    fireEvent.click(screen.getByRole("button", { name: fr.entries.saveDraft }));
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("Ligne 1 : compte introuvable dans le plan comptable.");
    expect(alert).toHaveTextContent("Ligne 2 : montant invalide.");
    expect(action).not.toHaveBeenCalled();

    fill(2, { debit: "100", credit: "100" });
    fireEvent.click(screen.getByRole("button", { name: fr.entries.saveDraft }));
    expect(screen.getByRole("alert")).toHaveTextContent("Ligne 2 : saisir un montant au débit ou au crédit.");
    expect(action).not.toHaveBeenCalled();
  });

  it("toutes les lignes retirées : « Ajoutez au moins une ligne »", () => {
    setup();
    // Libellé requis : sans lui, le navigateur bloque l'envoi avant nos contrôles.
    fireEvent.change(screen.getByLabelText(fr.entries.label), { target: { value: "Vente" } });
    fireEvent.click(screen.getByRole("button", { name: `${fr.entries.removeLine} 2` }));
    fireEvent.click(screen.getByRole("button", { name: `${fr.entries.removeLine} 1` }));
    expect(screen.queryAllByRole("listitem")).toHaveLength(0);
    fireEvent.click(screen.getByRole("button", { name: fr.entries.saveDraft }));
    expect(screen.getByRole("alert")).toHaveTextContent(fr.entries.noLines);
  });

  it("envoi : montants en chaînes, compte résolu par son numéro, intention et clé d'idempotence", async () => {
    const { calls } = setup();
    fireEvent.change(screen.getByLabelText(fr.entries.label), { target: { value: "  Vente comptant  " } });
    fireEvent.change(screen.getByLabelText(fr.entries.reference), { target: { value: "  " } });
    fill(1, { account: "521100 — Banque Ecobank", debit: "1 180 000", label: " Encaissement " });
    fill(2, { account: "701000 — libellé modifié à la main", credit: "1180000" });
    fireEvent.click(screen.getByRole("button", { name: fr.entries.addLine }));
    fill(3, { account: "411000", debit: "5" });
    fireEvent.click(screen.getByRole("button", { name: `${fr.entries.removeLine} 3` }));
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: fr.entries.saveAndPost }));
    });
    await waitFor(() => expect(calls).toHaveLength(1));
    const data = calls[0]!;
    expect(payload(data)).toEqual({
      journal_id: "jod",
      entry_date: "2027-03-15",
      reference: null,
      label: "Vente comptant",
      lines: [
        { account_id: "a521", label: "Encaissement", debit: "1180000", credit: "0" },
        { account_id: "a701", label: null, debit: "0", credit: "1180000" },
      ],
    });
    expect(data.get("intent")).toBe("post");
    expect(data.get("entry_id")).toBe("");
    expect(String(data.get("client_id"))).toMatch(/^[0-9a-f-]{36}$/);
  });

  it("sans droit de validation : seul le brouillon est proposé", () => {
    setup({ canPost: false });
    expect(screen.getByRole("button", { name: fr.entries.saveDraft })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: fr.entries.saveAndPost })).toBeNull();
  });

  it("brouillon existant : champs repris, comptes affichés, identifiant transmis", async () => {
    const initial: EditorEntry = {
      id: "e7",
      journal_id: "jvt",
      entry_date: "2027-02-01",
      reference: "FAC-12",
      label: "Facture 12",
      lines: [
        { account_id: "a411", label: null, debit: "590000", credit: "0" },
        { account_id: "a701", label: "HT", debit: "0", credit: "590000" },
      ],
    };
    const { calls } = setup({ initial });
    expect(screen.getByLabelText(fr.entries.journal)).toHaveValue("jvt");
    expect(screen.getByLabelText(fr.entries.reference)).toHaveValue("FAC-12");
    expect(line(1).getByLabelText(fr.entries.account)).toHaveValue("411000 — Clients");
    expect(screen.getByTestId("ecart")).toHaveTextContent(fr.entries.balanced);
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: fr.entries.saveDraft }));
    });
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0]!.get("entry_id")).toBe("e7");
    expect(calls[0]!.get("intent")).toBe("draft");
  });

  it("validation refusée : message de l'API affiché, brouillon créé repris au prochain envoi", async () => {
    const { calls } = setup({
      reply: { status: "error", message: "Période verrouillée.", errors: ["Date hors période ouverte"], data: { entryId: "e9" } },
    });
    fireEvent.change(screen.getByLabelText(fr.entries.label), { target: { value: "Vente" } });
    fill(1, { account: "521100", debit: "100" });
    fill(2, { account: "701000", credit: "100" });
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: fr.entries.saveAndPost }));
    });
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Période verrouillée.");
    expect(alert).toHaveTextContent("Date hors période ouverte");
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: fr.entries.saveAndPost }));
    });
    await waitFor(() => expect(calls).toHaveLength(2));
    expect(calls[1]!.get("entry_id")).toBe("e9");
    // Même clé d'idempotence aux deux envois : pas de second brouillon.
    expect(calls[1]!.get("client_id")).toBe(calls[0]!.get("client_id"));
  });
});
