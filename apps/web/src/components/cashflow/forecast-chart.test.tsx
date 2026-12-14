import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ForecastChart } from "./forecast-chart";
import type { DailyProjection, Forecast } from "@/lib/cashflow";
import { formatMoney } from "@/lib/format";

const labels = {
  balance: "Solde", inflow: "Entrées", outflow: "Sorties", week: "Semaine", table: "Prévision",
  balanceTitle: "Solde projeté, jour par jour", flowsTitle: "Entrées et sorties par semaine",
  lowest: "Point bas", status: "Statut", flat: "Solde constant", noFlows: "Aucun flux",
};
const day = (flow_date: string, balance: string, inflow: string, status: DailyProjection["status"] = "SAIN"): DailyProjection => ({
  flow_date, balance, inflow, outflow: "0", status, committed_inflow: inflow,
  committed_outflow: "0", estimated_inflow: "0", estimated_outflow: "0",
});
const forecast: Forecast = {
  as_of: "2026-11-09", horizon_days: 30, scenario: "NEUTRE", opening_total: "0",
  status: "SAIN", first_critical_date: null, lowest_balance: "0", lowest_balance_date: "2026-11-09",
  beyond_horizon_inflow: "0", beyond_horizon_outflow: "0", insufficient_data: false,
  history_months_used: 1, assumptions: {}, accounts: [], excluded_drafts: [],
  days: [day("2026-11-09", "123", "123"), day("2026-11-16", "9007199254741116", "9007199254740993")],
};

describe("ForecastChart", () => {
  it("expose les montants exacts de la semaine sélectionnée, même au-delà de MAX_SAFE_INTEGER", () => {
    render(<ForecastChart forecast={forecast} locale="fr" currency="GNF" labels={labels} />);
    const select = screen.getByRole("combobox", { name: "Semaine" });
    fireEvent.change(select, { target: { value: "2026-11-16" } });
    const values = screen.getAllByRole("definition").map((node) => node.textContent);
    expect(values).toEqual([formatMoney(9007199254740993n, "GNF"), formatMoney(0n, "GNF"), formatMoney(9007199254741116n, "GNF")]);
  });

  it("deux graphiques distincts, chacun sur sa propre échelle (jamais deux axes)", () => {
    render(<ForecastChart forecast={forecast} locale="fr" currency="GNF" labels={labels} />);
    expect(screen.getByRole("group", { name: "Solde projeté, jour par jour" })).toBeInTheDocument();
    expect(screen.getByRole("group", { name: "Entrées et sorties par semaine" })).toBeInTheDocument();
  });

  it("clavier sur le solde : jour annoncé avec son statut, semaine retenue synchronisée", () => {
    const tense: Forecast = { ...forecast, days: [day("2026-11-09", "500", "0"), day("2026-11-16", "-2000", "0", "CRITIQUE")] };
    render(<ForecastChart forecast={tense} locale="fr" currency="GNF" labels={labels} />);
    const chart = screen.getByRole("group", { name: "Solde projeté, jour par jour" });
    fireEvent.keyDown(chart, { key: "End" });
    expect(screen.getByText(/Solde -2\s000 GNF.*Statut Critique/)).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Semaine" })).toHaveValue("2026-11-16");
    expect(screen.getByText(/Point bas/)).toBeInTheDocument();
  });

  it("horizon sans mouvement : message explicite, pas de « point bas » trompeur", () => {
    const calm: Forecast = { ...forecast, days: [day("2026-12-15", "0", "0"), day("2026-12-22", "0", "0")] };
    render(<ForecastChart forecast={calm} locale="fr" currency="GNF" labels={labels} />);
    expect(screen.getByText("Solde constant")).toBeInTheDocument();
    expect(screen.getByText("Aucun flux")).toBeInTheDocument();
    expect(screen.queryByText(/Point bas/)).not.toBeInTheDocument();
  });

  it("ne rend pas de graphique sans données", () => {
    const { container } = render(<ForecastChart forecast={{ ...forecast, days: [] }} locale="en" currency="GNF" labels={labels} />);
    expect(container).toBeEmptyDOMElement();
  });
});
