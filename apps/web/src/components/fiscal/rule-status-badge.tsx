import { Badge } from "@/components/ui/badge";

export type FiscalRuleStatus = "sourced_official" | "sourced_secondary" | "unverified";

const VARIANT: Record<FiscalRuleStatus, "secondary" | "outline" | "destructive"> = {
  sourced_official: "secondary",
  sourced_secondary: "outline",
  unverified: "destructive",
};

/** Pastille de statut documentaire — jamais « certifié ». */
export function RuleStatusBadge({
  status,
  label,
}: {
  status: FiscalRuleStatus;
  label: string;
}) {
  return (
    <Badge variant={VARIANT[status]} data-status={status}>
      {label}
    </Badge>
  );
}

export function ruleStatusLabel(
  status: FiscalRuleStatus,
  labels: Record<FiscalRuleStatus, string>,
): string {
  return labels[status];
}
