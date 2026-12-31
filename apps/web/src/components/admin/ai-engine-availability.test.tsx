import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import {
  type AiEngineAvailability,
  AiEngineAvailabilityView,
  outageDuration,
} from "@/components/admin/ai-engine-availability";

const NOW = new Date("2026-12-31T10:00:00Z");
const window = (probes: number, ready: number, pct: number | null) => ({
  probes, ready, availability_pct: pct, latency_median_ms: probes ? 42 : null, latency_max_ms: probes ? 3001 : null,
});
const base: AiEngineAvailability = {
  active: true,
  interval_seconds: 300,
  failure_threshold: 3,
  last_probe_at: "2026-12-31T09:55:00Z",
  last_status: "ready",
  down: false,
  last_24h: window(288, 285, 98.96),
  last_7d: window(2016, 2000, 99.21),
  outages: [{ started_at: "2026-12-31T06:00:00Z", ended_at: "2026-12-31T06:25:00Z" }],
};

describe("disponibilité du moteur IA", () => {
  it("affiche l’état, les deux périodes et les pannes", () => {
    render(<AiEngineAvailabilityView data={base} locale="fr" now={NOW} />);
    expect(screen.getByText("En service")).toBeInTheDocument();
    expect(screen.getByText(/Prêt/)).toBeInTheDocument();
    expect(screen.getByText(/alerte après 3 échecs consécutifs/)).toBeInTheDocument();
    expect(screen.getByText("98,96 %")).toBeInTheDocument();
    expect(screen.getByText("285 sondes prêtes sur 288")).toBeInTheDocument();
    const rows = screen.getAllByRole("row");
    expect(rows).toHaveLength(2);
    expect(within(rows[1]!).getByText("25 min")).toBeInTheDocument();
  });

  it("signale une panne en cours, en anglais", () => {
    const data: AiEngineAvailability = {
      ...base,
      down: true,
      last_status: "unreachable",
      outages: [{ started_at: "2026-12-31T08:30:00Z", ended_at: null }],
    };
    render(<AiEngineAvailabilityView data={data} locale="en" now={NOW} />);
    expect(screen.getByText("Outage in progress")).toBeInTheDocument();
    expect(screen.getByText(/Unreachable/)).toBeInTheDocument();
    expect(screen.getByText("ongoing")).toBeInTheDocument();
    expect(screen.getByText("1 h 30 min")).toBeInTheDocument();
  });

  it("explique une supervision inactive et une période sans sonde", () => {
    const { rerender } = render(<AiEngineAvailabilityView data={{ ...base, active: false }} locale="fr" now={NOW} />);
    expect(screen.getByRole("status")).toHaveTextContent("Supervision inactive");
    rerender(
      <AiEngineAvailabilityView
        data={{ ...base, last_probe_at: null, last_status: null, last_24h: window(0, 0, null), last_7d: window(0, 0, null), outages: [] }}
        locale="fr"
        now={NOW}
      />,
    );
    expect(screen.getByText(/aucune pour l’instant/)).toBeInTheDocument();
    expect(screen.getByText("Aucune panne notifiée.")).toBeInTheDocument();
    expect(screen.getAllByText("—").length).toBeGreaterThan(0);
  });

  it("formate les durées de panne", () => {
    expect(outageDuration("2026-12-31T09:00:00Z", "2026-12-31T09:07:00Z", NOW, "fr")).toBe("7 min");
    expect(outageDuration("2026-12-29T08:00:00Z", null, NOW, "fr")).toBe("2 j 2 h");
    expect(outageDuration("2026-12-29T08:00:00Z", null, NOW, "en")).toBe("2 d 2 h");
  });
});
