import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { DataTable } from "./data-table";

describe("DataTable (tables professionnelles)", () => {
  it("table sémantique dans une région navigable au clavier, étiquetée", () => {
    render(
      <DataTable label="Balance générale">
        <thead>
          <tr>
            <th>Compte</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td>571</td>
          </tr>
        </tbody>
      </DataTable>,
    );
    const region = screen.getByRole("region", { name: "Balance générale" });
    expect(region).toHaveAttribute("tabindex", "0");
    expect(screen.getByRole("table", { name: "Balance générale" })).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "Compte" })).toBeInTheDocument();
    expect(screen.getByText("571")).toBeInTheDocument();
  });

  it("densité compacte resserre les lignes ; desktopOnly masque la table sur mobile", () => {
    render(
      <DataTable label="Grand-livre" density="compact" desktopOnly>
        <thead>
          <tr>
            <th>Compte</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td>411</td>
          </tr>
        </tbody>
      </DataTable>,
    );
    expect(screen.getByRole("table", { name: "Grand-livre" })).toHaveClass("[&_td]:py-1.5");
    expect(screen.getByRole("region", { name: "Grand-livre" })).toHaveClass("hidden", "sm:block");
  });

  it("densité confortable par défaut (padding standard)", () => {
    render(
      <DataTable label="Ventes">
        <thead>
          <tr>
            <th>Document</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td>FAC-2026-00001</td>
          </tr>
        </tbody>
      </DataTable>,
    );
    expect(screen.getByRole("table", { name: "Ventes" })).toHaveClass("[&_td]:py-3");
    expect(screen.getByRole("region", { name: "Ventes" })).not.toHaveClass("hidden");
  });
});
