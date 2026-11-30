import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { TableDensitySelect } from "./table-density-select";

describe("TableDensitySelect (préférence de densité)", () => {
  it("sélecteur étiqueté, valeur initiale issue de la préférence enregistrée", () => {
    render(
      <TableDensitySelect
        density="compact"
        labels={{ density: "Densité des tables", comfortable: "Confortable", compact: "Compacte" }}
      />,
    );
    const select = screen.getByRole("combobox", { name: "Densité des tables" });
    expect(select).toHaveAttribute("name", "densite");
    expect(select).toHaveValue("compact");
    expect(screen.getByRole("option", { name: "Confortable" })).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "Compacte" })).toBeInTheDocument();
  });

  it("densité confortable par défaut quand aucune préférence n'est posée", () => {
    render(
      <TableDensitySelect
        density="comfortable"
        labels={{ density: "Densité", comfortable: "Confortable", compact: "Compacte" }}
      />,
    );
    expect(screen.getByRole("combobox", { name: "Densité" })).toHaveValue("comfortable");
  });
});
