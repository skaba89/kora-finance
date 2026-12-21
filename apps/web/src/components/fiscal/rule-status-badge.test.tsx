import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { RuleStatusBadge, ruleStatusLabel } from "./rule-status-badge";

const LABELS = {
  sourced_official: "Source officielle",
  sourced_secondary: "Source secondaire",
  unverified: "Non vérifiée",
} as const;

describe("RuleStatusBadge", () => {
  it("affiche le statut documentaire sans jamais dire certifié", () => {
    render(<RuleStatusBadge status="sourced_official" label={LABELS.sourced_official} />);
    expect(screen.getByText("Source officielle")).toBeInTheDocument();
    expect(screen.getByText("Source officielle")).toHaveAttribute("data-status", "sourced_official");
    expect(screen.queryByText(/certifi/i)).not.toBeInTheDocument();
  });

  it("mappe les trois statuts connus", () => {
    expect(ruleStatusLabel("sourced_secondary", LABELS)).toBe("Source secondaire");
    expect(ruleStatusLabel("unverified", LABELS)).toBe("Non vérifiée");
  });
});
