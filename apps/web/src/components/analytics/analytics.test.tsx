import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { ActionState } from "@/lib/actions/state";

import { AxisAllocationForm } from "./axis-allocation-form";
import { AxisHistory } from "./axis-history";
import { AxisReport } from "./axis-report";
import { AxisCatalogue, AxisSetup } from "./axis-setup";

const P1 = { id: "11111111-1111-4111-8111-111111111111", code: "P1", label: "Pont" };
const P2 = { id: "22222222-2222-4222-8222-222222222222", code: "P2", label: "Route" };
const TEMPLATE = { id: "33333333-3333-4333-8333-333333333333", name: "Clé 60/40", weights: [{ value_id: P1.id, weight: 60 }, { value_id: P2.id, weight: 40 }] };

const margin = (income: string, expenses: string, result: string) => ({ income, expenses, margin: result });
const report = {
  axis_id: "a", axis_code: "PROJET", axis_label: "Projets", date_from: "2026-01-01", date_to: "2026-12-31",
  rows: [{ value_id: P1.id, code: "P1", label: "Pont", ...margin("9007199254740993", "1001", "9007199254739992") }],
  other_values: null,
  unallocated: margin("0", "500", "-500"),
  total: margin("9007199254740993", "1501", "9007199254739492"),
  ledger: margin("9007199254740993", "1501", "9007199254739492"),
  reconciled: true,
};

const digits = (element: HTMLElement) => (element.textContent ?? "").replace(/\s/g, "");

describe("rapport de marge par axe", () => {
  it("affiche valeurs, non ventilé et total sans perte de précision, et le rapprochement", () => {
    render(<AxisReport report={report} currency="GNF" english={false} />);
    const table = screen.getByRole("table", { name: "Marge par valeur de l'axe PROJET" });
    expect(digits(within(table).getByRole("row", { name: /Pont/ }))).toContain("9007199254739992GNF");
    expect(digits(within(table).getByRole("row", { name: /Non ventilé/ }))).toContain("-500GNF");
    expect(digits(within(table).getByRole("row", { name: /Total de l'axe/ }))).toContain("9007199254739492GNF");
    expect(within(table).queryByRole("row", { name: /Autres valeurs/ })).toBeNull();
    // Téléphone : mêmes lignes sous forme de fiches.
    expect(within(screen.getByRole("list", { name: /Marge par valeur/ })).getAllByRole("listitem")).toHaveLength(3);
    expect(screen.getByRole("status")).toHaveTextContent("Rapproché du grand livre");
  });

  it("regroupe les valeurs filtrées et alerte en cas d'écart", () => {
    render(<AxisReport report={{ ...report, other_values: margin("0", "7", "-7"), reconciled: false }} currency="GNF" english />);
    expect(screen.getByRole("row", { name: /Other values \(filtered out\)/ })).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("Difference with the general ledger");
  });

  it("explique une période sans mouvement", () => {
    const zero = margin("0", "0", "0");
    render(<AxisReport report={{ ...report, rows: [], unallocated: zero, total: zero, ledger: zero }} currency="GNF" english={false} />);
    expect(screen.getByText("Aucun produit ni charge validé sur cette période.")).toBeInTheDocument();
    expect(screen.queryByRole("table")).toBeNull();
  });
});

describe("ventilation d'une ligne sur un axe", () => {
  function setup(correction?: { weights: Record<string, number> }, result: ActionState = { status: "success", message: "Enregistré" }) {
    const action = vi.fn(async (_state: ActionState, _formData: FormData) => result);
    render(<AxisAllocationForm action={action} lineId="l1" values={[P1, P2]} templates={[TEMPLATE]} english={false} correction={correction} />);
    return action;
  }

  it("transmet les poids par valeur et le modèle choisi, sans motif à la ventilation initiale", async () => {
    const action = setup();
    expect(screen.queryByRole("textbox", { name: /Motif/ })).toBeNull();
    fireEvent.change(screen.getByRole("spinbutton", { name: "P1 — Pont" }), { target: { value: "3" } });
    fireEvent.change(screen.getByRole("combobox", { name: "Modèle de ventilation" }), { target: { value: TEMPLATE.id } });
    fireEvent.click(screen.getByRole("button", { name: "Ventiler sur l'axe" }));
    await waitFor(() => expect(action).toHaveBeenCalledOnce());
    const sent = action.mock.calls[0]![1];
    expect(sent.get(`poids_${P1.id}`)).toBe("3");
    expect(sent.get("template_id")).toBe(TEMPLATE.id);
  });

  it("propose les poids courants, exige un motif et affiche un conflit de version", async () => {
    setup({ weights: { [P2.id]: 4 } }, { status: "error", message: "Ventilation corrigée entre-temps" });
    expect(screen.getByRole("spinbutton", { name: "P2 — Route" })).toHaveValue(4);
    const reason = screen.getByRole("textbox", { name: /Motif/ });
    expect(reason).toBeRequired();
    fireEvent.change(reason, { target: { value: "Mauvais projet" } });
    fireEvent.click(screen.getByRole("button", { name: "Enregistrer la correction" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Ventilation corrigée entre-temps");
  });
});

describe("historique des versions", () => {
  it("présente la version courante, les motifs et la ventilation initiale", () => {
    const versions = [
      { version: 2, reason: "Mauvais projet", template_id: TEMPLATE.id, created_at: "2026-03-02T10:00:00Z", shares: [{ value_id: P2.id, weight: 1, amount: "-1001" }] },
      { version: 1, reason: null, template_id: null, created_at: "2026-03-01T10:00:00Z", shares: [{ value_id: P1.id, weight: 1, amount: "-1001" }] },
    ];
    render(<AxisHistory versions={versions} values={[P1, P2]} templates={[TEMPLATE]} currency="GNF" english={false} />);
    const history = screen.getByRole("list", { name: "Historique des versions" });
    expect(history).toHaveTextContent(/Version 2 · courante/);
    expect(history).toHaveTextContent("Motif : Mauvais projet");
    expect(history).toHaveTextContent("Modèle : Clé 60/40");
    expect(history).toHaveTextContent("Ventilation initiale");
    expect(digits(history)).toContain("-1001GNF");
  });
});

describe("paramétrage des axes", () => {
  const action = async () => ({ status: "success" }) as ActionState;

  it("un lecteur voit axes, valeurs et modèles sans aucun formulaire", () => {
    render(
      <>
        <AxisCatalogue axes={[{ ...P1, code: "PROJET", label: "Projets", is_active: true }]} english={false} />
        <AxisSetup axis={{ code: "PROJET", label: "Projets" }} values={[P1, P2]} valuesTotal={2} templates={[TEMPLATE]} english={false} />
      </>,
    );
    expect(screen.getByText("P1 × 60 · P2 × 40")).toBeInTheDocument();
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.queryByRole("textbox")).toBeNull();
  });

  it("explique les états vides et ne propose pas de modèle sans valeur", () => {
    render(<AxisSetup axis={{ code: "PROJET", label: "Projets" }} values={[]} valuesTotal={0} templates={[]} actions={{ createValue: action, createTemplate: action }} english={false} />);
    expect(screen.getByText(/Aucune valeur : créez-en une/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Créer la valeur" })).toBeInTheDocument();
    expect(screen.queryByText("Nouveau modèle")).toBeNull();
  });
});
