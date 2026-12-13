import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { components } from "@/lib/api/schema";
import { formatDate } from "@/lib/format";
import type { Locale } from "@/lib/i18n/config";
import { interpolate } from "@/lib/i18n/interpolate";

import { type UsageLabels, UsageTile } from "./usage-tile";

type Scope = components["schemas"]["ScopeConsumptionOut"];
type Mode = components["schemas"]["FirmUsageOut"]["mode"];

/** Abonnement en cours vu par le client, en lecture seule. */
export function ScopeUsageCard({ scope, mode, t, locale }: {
  scope: Scope; mode: Mode; t: UsageLabels; locale: Locale;
}) {
  return (
    <Card className="max-w-3xl">
      <CardHeader>
        <CardTitle className="text-base">
          {scope.kind === "firm" ? t.firmScope : t.companyScope}
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        {scope.dossiers && scope.collaborators ? (
          <>
            <div className="grid gap-3 sm:grid-cols-2">
              <UsageTile label={t.dossiers} usage={scope.dossiers} t={t} />
              <UsageTile
                label={scope.kind === "firm" ? t.firmMembers : t.collaborators}
                usage={scope.collaborators}
                t={t}
              />
            </div>
            <p className="text-muted-foreground text-sm">
              {interpolate(t.period, {
                start: formatDate(scope.starts_on, locale),
                end: formatDate(scope.ends_on, locale),
              })}
            </p>
            <p className="text-muted-foreground text-sm">{t[mode]}</p>
          </>
        ) : (
          <p className="text-muted-foreground text-sm">{t.hidden}</p>
        )}
      </CardContent>
    </Card>
  );
}
