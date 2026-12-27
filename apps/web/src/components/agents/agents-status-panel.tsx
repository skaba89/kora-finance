import type { components } from "@/lib/api/schema";
import { formatDateTime } from "@/lib/format";
import type { Locale } from "@/lib/i18n/config";
import { interpolate } from "@/lib/i18n/interpolate";
import type { Dictionary } from "@/lib/i18n/server";

type Status = components["schemas"]["AgentsStatusOut"];
type View = Dictionary["aiAgents"]["status"];

/**
 * État des agents du dossier (A10b) : ce qui laisse partir ou retient les exécutions.
 * Composant d'affichage : tout vient de l'API (aucun calcul). Un moteur choisi mais
 * indisponible est annoncé (`role="alert"`) au lieu d'un écran qui ne dit rien.
 */
export function AgentsStatusPanel({ status, locale, view }: { status: Status; locale: Locale; view: View }) {
  const flag = (on: boolean, yes: string, no: string) => (
    <span className={on ? "text-success" : "text-warning"}>{on ? yes : no}</span>
  );
  return (
    <section aria-labelledby="etat-titre" className="mb-8 space-y-3 rounded-lg border p-4">
      <h2 id="etat-titre" className="font-medium">{view.title}</h2>
      {status.degraded ? (
        <p className="rounded-md bg-destructive/10 p-2 text-destructive text-sm" role="alert">
          {status.gateway === "unreachable"
            ? view.gatewayUnreachable
            : status.gateway === "not_ready"
              ? view.gatewayNotReady
              : view.engineNotConfigured}
        </p>
      ) : null}
      <dl className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
        <div>
          <dt className="text-muted-foreground text-xs">{view.orchestrator}</dt>
          <dd>{flag(status.agents_enabled, view.on, view.offGlobal)}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground text-xs">{view.module}</dt>
          <dd>{flag(status.module_enabled, view.on, view.offModule)}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground text-xs">{view.window}</dt>
          <dd>
            {interpolate(view.windowHours, { start: status.window_start_hour, end: status.window_end_hour })} ·{" "}
            {flag(status.window_open, view.windowOpen, view.windowClosed)}
          </dd>
        </div>
        <div>
          <dt className="text-muted-foreground text-xs">{view.quota}</dt>
          <dd className="tabular-nums">
            {interpolate(view.quotaValue, { used: status.runs_today, limit: status.daily_limit })}
          </dd>
        </div>
        <div>
          <dt className="text-muted-foreground text-xs">{view.engine}</dt>
          <dd>
            {view.engines[status.engine]}
            {status.engine === "dsig" ? ` · ${view.gateways[status.gateway]}` : null}
          </dd>
        </div>
        <div>
          <dt className="text-muted-foreground text-xs">{view.failures}</dt>
          <dd className="tabular-nums">{interpolate(view.failuresValue, { n: status.failures_7d })}</dd>
        </div>
      </dl>
      {status.recent_failures.length ? (
        <ul className="space-y-1 text-muted-foreground text-xs">
          {status.recent_failures.map((failure) => (
            <li key={`${failure.agent}-${failure.finished_at}`}>
              <span className="font-mono">{failure.agent}</span> · {failure.code ?? view.noCode} ·{" "}
              {formatDateTime(failure.finished_at, locale)}
            </li>
          ))}
        </ul>
      ) : null}
      <p className="text-muted-foreground text-xs">{view.engineNote}</p>
    </section>
  );
}
