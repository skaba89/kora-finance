import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { components } from "@/lib/api/schema";
import { fr } from "@/lib/i18n/fr";
import { AgentsStatusPanel } from "./agents-status-panel";

type Status = components["schemas"]["AgentsStatusOut"];

const base: Status = {
  agents_enabled: true,
  module_enabled: true,
  window_start_hour: 19,
  window_end_hour: 7,
  window_open: false,
  runs_today: 3,
  daily_limit: 50,
  failures_7d: 1,
  recent_failures: [{ agent: "pieces.preparation", code: "timeout", finished_at: "2026-12-26T20:00:00+00:00" }],
  engine: "dsig",
  engine_ready: true,
  gateway: "ready",
  degraded: false,
};

const show = (status: Status) =>
  render(<AgentsStatusPanel status={status} locale="fr" view={fr.aiAgents.status} />);

describe("AgentsStatusPanel", () => {
  it("affiche quota, plage, moteur et échecs sans alerte quand tout va bien", () => {
    show(base);
    expect(screen.getByText("3 sur 50")).toBeInTheDocument();
    expect(screen.getByText(/fermée, les exécutions attendent/)).toBeInTheDocument();
    expect(screen.getByText(/Passerelle DSIG \(modèle local\) · prête/)).toBeInTheDocument();
    expect(screen.getByText(/timeout/)).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("annonce explicitement une passerelle injoignable", () => {
    show({ ...base, gateway: "unreachable", degraded: true });
    expect(screen.getByRole("alert")).toHaveTextContent("la passerelle DSIG ne répond pas");
  });

  it("annonce un moteur non configuré et un orchestrateur coupé", () => {
    show({ ...base, engine: "claude", engine_ready: false, gateway: "not_applicable", degraded: true, agents_enabled: false });
    expect(screen.getByRole("alert")).toHaveTextContent("n'est pas configuré");
    expect(screen.getByText("Coupé sur ce serveur : aucun agent ne tourne")).toBeInTheDocument();
  });
});
