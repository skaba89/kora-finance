import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { MonthlyChart } from "./monthly-chart";

const labels = { revenue: "Chiffre d'affaires", expenses: "Charges", gap: "Écart CA − charges", empty: "Aucun montant", month: "Mois", table: "Voir les chiffres", title: "CA et charges" };
const points = [
  { month: "2026-10-01", revenue: "155230000", expenses: "119745000" },
  { month: "2026-11-01", revenue: "0", expenses: "9007199254740993" },
];

describe("MonthlyChart", () => {
  it("clavier : le mois actif est annoncé avec ses montants exacts et l'écart, même au-delà de 2^53", () => {
    render(<MonthlyChart points={points} currency="GNF" locale="fr" labels={labels} />);
    const chart = screen.getByRole("group", { name: "CA et charges" });
    fireEvent.keyDown(chart, { key: "Home" });
    expect(screen.getByText(/octobre 2026 : Chiffre d'affaires 155\s230\s000 GNF, Charges 119\s745\s000 GNF, Écart CA − charges 35\s485\s000 GNF/)).toBeInTheDocument();
    fireEvent.keyDown(chart, { key: "ArrowRight" });
    expect(screen.getByText(/Charges 9\s007\s199\s254\s740\s993 GNF, Écart CA − charges -9\s007\s199\s254\s740\s993 GNF/)).toBeInTheDocument();
    fireEvent.keyDown(chart, { key: "Escape" });
    expect(screen.queryByText(/novembre 2026 :/)).not.toBeInTheDocument();
  });

  it("axe gradué en montants abrégés, zéro compris", () => {
    render(<MonthlyChart points={points.slice(0, 1)} currency="GNF" locale="fr" labels={labels} />);
    const ticks = screen.getByRole("group", { name: "CA et charges" }).querySelectorAll("text");
    const texts = [...ticks].map((node) => node.textContent?.replace(/\s/g, " "));
    expect(texts).toEqual(expect.arrayContaining(["0", "50 M", "100 M", "150 M", "200 M"]));
  });
});
