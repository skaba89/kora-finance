import { configure, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { type AssistantActions, ImportAssistant } from "@/components/ledger/import-assistant";
import { fr } from "@/lib/i18n/fr";
import type { Inspection, Simulation } from "@/lib/import-mapping";

// Quatre étapes asynchrones par test : marge pour une machine chargée.
configure({ asyncUtilTimeout: 5000 });
vi.setConfig({ testTimeout: 30_000 });

const t = fr.imports.assistant;
const amounts = [{ decimal_separator: "none" as const, thousands_separator: "none" as const }];
const HEADERS = ["Jnl", "Pièce", "Date", "Compte", "Libellé", "Débit", "Crédit"];

const INSPECTION: Inspection = {
  encoding: "utf-8",
  encoding_certain: true,
  delimiter: ";",
  delimiter_certain: true,
  sheet: 0,
  sheets: [],
  header_row: 1,
  rows: 2,
  columns: HEADERS.map((header, index) => ({
    index,
    header,
    samples: [],
    date_formats: header === "Date" ? ["DD/MM/YYYY" as const] : [],
    amount_formats: index > 4 ? amounts : [],
  })),
  proposed_columns: { journal: 0, entry: 1, date: 2, account: 3, label: 4, debit: 5, credit: 6 },
};

const SIMULATION: Simulation = {
  ready: false,
  source_rows: 2,
  blank_rows: 0,
  ignored_rows: 0,
  rejected_rows: 1,
  unreadable_amounts: 0,
  entries: 1,
  source_debit: "1500",
  source_credit: "1500",
  ignored_debit: "0",
  ignored_credit: "0",
  target_debit: "0",
  target_credit: "1500",
  gap_debit: "1500",
  gap_credit: "0",
  imbalance: "-1500",
  unresolved: 1,
  accounts: [
    { source: "57100", rows: 1, target: null, status: "unresolved", suggestion: "571" },
    { source: "701", rows: 1, target: "701", status: "exact", suggestion: null },
  ],
  journals: [{ source: "VT", rows: 2, target: "VT", status: "exact", suggestion: null }],
  issue_count: 1,
  issues: [{ row: 2, code: "unresolved_account" }],
  warning_count: 0,
  warnings: [],
  unbalanced_entries: [],
  previous_imports: [],
};

const READY: Simulation = {
  ...SIMULATION,
  ready: true,
  rejected_rows: 0,
  target_debit: "1500",
  gap_debit: "0",
  imbalance: "0",
  unresolved: 0,
  issue_count: 0,
  issues: [],
  warning_count: 1,
  warnings: [{ row: 2, code: "probable_existing_entry" }],
};

function setup(overrides: Partial<AssistantActions> = {}) {
  const actions: AssistantActions = {
    deposit: vi.fn(async () => ({ status: "success" as const, sourceId: "s1", inspection: INSPECTION })),
    inspect: vi.fn(),
    simulate: vi.fn(async (_source, config) => ({
      status: "success" as const,
      simulation: config.accounts?.["57100"] === "571" ? READY : SIMULATION,
    })),
    stage: vi.fn(async () => ({
      status: "success" as const,
      batchId: "b1",
      expiresAt: "2026-12-13T10:00:00Z",
      report: { rows: 2, entries: 1, debit: "1500", credit: "1500", valid: true, issue_count: 0, issues: [] },
    })),
    saveProfile: vi.fn(),
    deleteProfile: vi.fn(),
    confirm: vi.fn(async () => ({
      status: "success" as const,
      confirmation: { confirmed_at: "2026-12-12T10:00:00Z", entries: 1, lines: 2, debit: "1500", credit: "1500" },
    })),
    cancel: vi.fn(),
    ...overrides,
  };
  render(
    <ImportAssistant
      actions={actions}
      accounts={[{ number: "571", label: "Caisse" }, { number: "701", label: "Ventes" }]}
      journals={[{ code: "VT", label: "Ventes", opening: false }, { code: "AN", label: "À-nouveaux", opening: true }]}
      years={[{ id: "y1", label: "2026" }]}
      profiles={[]}
      companyId="11111111-1111-1111-1111-111111111111"
      labels={fr.imports}
      locale="fr"
    />,
  );
  return actions;
}

async function deposit() {
  fireEvent.change(screen.getByLabelText(t.file), { target: { files: [new File(["x"], "export.csv")] } });
  await press(t.deposit);
}

/** Les boutons reprennent leur libellé une fois la transition terminée. */
const press = async (name: string) => {
  const button = await screen.findByRole("button", { name });
  await waitFor(() => expect(button).toBeEnabled());
  fireEvent.click(button);
};
const step = (name: string) => screen.findByRole("heading", { level: 2, name: new RegExp(name) });

describe("assistant de migration", () => {
  it("conduit du fichier à la confirmation, sans appliquer de suggestion d'office", async () => {
    const actions = setup();
    await deposit();
    // Le focus suit l'étape : utilisable au clavier et au lecteur d'écran.
    const heading = await step(t.steps.columns);
    await waitFor(() => expect(heading).toHaveFocus());
    await press(t.next);
    await step(t.steps.values);
    expect(screen.getByText("1 valeurs à associer")).toBeInTheDocument();
    const account = screen.getByRole("combobox", { name: "Correspondance de 57100" });
    expect(account).toHaveValue("");
    await press("Utiliser 571");
    expect(account).toHaveValue("571");
    expect(screen.getByText(t.allResolved)).toBeInTheDocument();

    await press(t.simulate);
    await step(t.steps.simulation);
    expect(screen.getByText(t.simulationReady)).toBeInTheDocument();
    expect(screen.getByText(t.codes.probable_existing_entry!)).toBeInTheDocument();
    // Doublon signalé : il faut l'avoir examiné pour continuer.
    const prepare = await screen.findByRole("button", { name: t.prepare });
    expect(prepare).toBeDisabled();
    fireEvent.click(screen.getByRole("checkbox", { name: t.acknowledge }));
    fireEvent.click(prepare);
    await step(t.steps.confirm);
    expect(actions.stage).toHaveBeenCalledWith("s1", expect.objectContaining({ kind: "journal" }), null, null, true);
    expect(actions.confirm).not.toHaveBeenCalled();
    await press(fr.imports.confirm);
    expect(await screen.findByText(fr.imports.confirmedTitle)).toBeInTheDocument();
  });

  it("affiche une erreur sans perdre la saisie et propose de redéposer un fichier expiré", async () => {
    const actions = setup({
      simulate: vi.fn(async () => ({
        status: "error" as const,
        message: "Fichier source introuvable ou expiré.",
        errors: [],
        expired: true,
      })),
    });
    await deposit();
    await step(t.steps.columns);
    fireEvent.change(screen.getByLabelText(t.fixedJournal), { target: { value: "VT" } });
    await press(t.next);
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("introuvable ou expiré");
    await waitFor(() => expect(alert).toHaveFocus());
    await press(t.depositAgain);
    await waitFor(() => expect(actions.deposit).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
    expect(screen.getByLabelText(t.fixedJournal)).toHaveValue("VT");
  });

  it("conserve la saisie quand le réseau tombe", async () => {
    setup({ deposit: vi.fn(async () => Promise.reject(new Error("réseau"))) });
    await deposit();
    expect(await screen.findByRole("alert")).toHaveTextContent(t.networkError);
    expect(await screen.findByRole("button", { name: t.deposit })).toBeEnabled();
  });

  it("demande l'exercice et le journal d'à-nouveaux pour une balance", async () => {
    setup();
    fireEvent.click(screen.getByRole("radio", { name: t.kinds.opening_balance }));
    await deposit();
    await step(t.steps.columns);
    expect(screen.getByLabelText(t.fiscalYear)).toHaveValue("y1");
    expect(screen.getByLabelText(t.openingJournal)).toHaveValue("AN");
    expect(screen.queryByLabelText(t.dateFormat)).toBeNull();
  });
});
