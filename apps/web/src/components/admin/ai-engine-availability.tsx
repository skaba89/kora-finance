import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { components } from "@/lib/api/schema";
import { formatDateTime } from "@/lib/format";
import type { Locale } from "@/lib/i18n/config";

export type AiEngineAvailability = components["schemas"]["AiEngineAvailabilityOut"];
type Window = components["schemas"]["AiEngineWindowOut"];

const STATUS: Record<string, [string, string]> = {
  ready: ["Prêt", "Ready"],
  not_ready: ["Pas prêt", "Not ready"],
  unreachable: ["Injoignable", "Unreachable"],
};

/** Durée lisible d'une panne (minutes, heures et minutes, jours et heures). */
export function outageDuration(startedAt: string, endedAt: string | null, now: Date, locale: Locale) {
  const end = endedAt ? new Date(endedAt) : now;
  const minutes = Math.max(0, Math.round((end.getTime() - new Date(startedAt).getTime()) / 60_000));
  const unit = locale === "en" ? { d: "d", h: "h", m: "min" } : { d: "j", h: "h", m: "min" };
  if (minutes < 60) return `${minutes} ${unit.m}`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours} ${unit.h} ${minutes % 60} ${unit.m}`;
  return `${Math.floor(hours / 24)} ${unit.d} ${hours % 24} ${unit.h}`;
}

function percent(value: number | null, locale: Locale) {
  if (value === null) return "—";
  return `${value.toLocaleString(locale === "en" ? "en-GB" : "fr-FR", { maximumFractionDigits: 2 })} %`;
}

function WindowCard({ title, window, locale }: { title: string; window: Window; locale: Locale }) {
  const en = locale === "en";
  return (
    <Card>
      <CardHeader><CardTitle>{title}</CardTitle></CardHeader>
      <CardContent className="space-y-1 text-sm">
        <p className="text-3xl font-semibold tabular-nums">{percent(window.availability_pct, locale)}</p>
        <p className="text-muted-foreground">
          {en
            ? `${window.ready} ready probes out of ${window.probes}`
            : `${window.ready} sondes prêtes sur ${window.probes}`}
        </p>
        <p className="text-muted-foreground">
          {en ? "Probe time (median / max): " : "Durée de sonde (médiane / max) : "}
          {window.latency_median_ms === null ? "—" : `${window.latency_median_ms} ms`}
          {" / "}
          {window.latency_max_ms === null ? "—" : `${window.latency_max_ms} ms`}
        </p>
      </CardContent>
    </Card>
  );
}

/** Tableau de disponibilité du moteur IA (A12), données déjà lues par la page. */
export function AiEngineAvailabilityView({ data, locale, now }: {
  data: AiEngineAvailability; locale: Locale; now: Date;
}) {
  const en = locale === "en";
  const label = (fr: string, english: string) => (en ? english : fr);
  if (!data.active) {
    return (
      <p role="status" className="text-muted-foreground text-sm">
        {label(
          "Supervision inactive : aucune passerelle IA n’est configurée, ou KORA_AI_MONITOR_ENABLED vaut false.",
          "Monitoring inactive: no AI gateway is configured, or KORA_AI_MONITOR_ENABLED is false.",
        )}
      </p>
    );
  }
  const status = data.last_status ? STATUS[data.last_status] : null;
  return (
    <div className="space-y-4">
      <div role="status" className="flex flex-wrap items-center gap-3 text-sm">
        {data.down ? (
          <Badge variant="destructive">{label("Panne en cours", "Outage in progress")}</Badge>
        ) : (
          <Badge variant="secondary">{label("En service", "Operational")}</Badge>
        )}
        <span>
          {label("Dernière sonde : ", "Last probe: ")}
          {data.last_probe_at
            ? `${formatDateTime(data.last_probe_at, locale)} — ${status ? label(status[0], status[1]) : data.last_status}`
            : label("aucune pour l’instant", "none yet")}
        </span>
        <span className="text-muted-foreground">
          {label(
            `Sonde toutes les ${Math.round(data.interval_seconds / 60)} min ; alerte après ${data.failure_threshold} échecs consécutifs.`,
            `Probe every ${Math.round(data.interval_seconds / 60)} min; alert after ${data.failure_threshold} consecutive failures.`,
          )}
        </span>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <WindowCard title={label("Dernières 24 h", "Last 24 h")} window={data.last_24h} locale={locale} />
        <WindowCard title={label("7 derniers jours", "Last 7 days")} window={data.last_7d} locale={locale} />
      </div>
      <Card>
        <CardHeader><CardTitle>{label("Dernières pannes", "Recent outages")}</CardTitle></CardHeader>
        <CardContent>
          {data.outages.length === 0 ? (
            <p className="text-muted-foreground text-sm">{label("Aucune panne notifiée.", "No outage notified.")}</p>
          ) : (
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left">
                  <th className="py-1 font-medium">{label("Début", "Start")}</th>
                  <th className="py-1 font-medium">{label("Fin", "End")}</th>
                  <th className="py-1 font-medium">{label("Durée", "Duration")}</th>
                </tr>
              </thead>
              <tbody>
                {data.outages.map((outage) => (
                  <tr key={outage.started_at} className="border-t">
                    <td className="py-1">{formatDateTime(outage.started_at, locale)}</td>
                    <td className="py-1">
                      {outage.ended_at ? formatDateTime(outage.ended_at, locale) : label("en cours", "ongoing")}
                    </td>
                    <td className="py-1 tabular-nums">{outageDuration(outage.started_at, outage.ended_at, now, locale)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
