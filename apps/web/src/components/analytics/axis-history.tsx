import type { components } from "@/lib/api/schema";
import { formatDateTime, formatMoney } from "@/lib/format";

import type { AxisTemplate, AxisValue } from "./axis-allocation-form";

type Version = components["schemas"]["AxisVersionOut"];

/** Versions d'une ventilation, de la plus récente à l'initiale (jamais modifiées). */
export function AxisHistory({ versions, values, templates, currency, english }: {
  versions: Version[]; values: AxisValue[]; templates: AxisTemplate[]; currency: string; english: boolean;
}) {
  const tr = (fr: string, en: string) => (english ? en : fr);
  const locale = english ? "en" : "fr";
  const names = new Map(values.map(value => [value.id, `${value.code} — ${value.label}`]));
  const templateNames = new Map(templates.map(template => [template.id, template.name]));
  if (versions.length === 0) return <p role="status" className="text-muted-foreground text-sm">{tr("Ligne non ventilée sur cet axe.", "Line not allocated on this axis.")}</p>;
  return (
    <ol className="space-y-3" aria-label={tr("Historique des versions", "Version history")}>
      {versions.map((version, index) => (
        <li key={version.version} className="rounded-lg border p-3 text-sm">
          <p className="font-medium">
            {tr(`Version ${version.version}`, `Version ${version.version}`)}
            {index === 0 && ` · ${tr("courante", "current")}`}
            <span className="text-muted-foreground font-normal"> · {formatDateTime(version.created_at, locale)}</span>
          </p>
          <p className="text-muted-foreground wrap-anywhere">{version.reason === null ? tr("Ventilation initiale", "Initial allocation") : tr(`Motif : ${version.reason}`, `Reason: ${version.reason}`)}</p>
          {version.template_id && <p className="text-muted-foreground">{tr("Modèle", "Template")} : {templateNames.get(version.template_id) ?? version.template_id}</p>}
          <ul className="mt-2 divide-y">
            {version.shares.map(share => (
              <li key={share.value_id} className="flex flex-wrap justify-between gap-2 py-1">
                <span>{names.get(share.value_id) ?? share.value_id} <span className="text-muted-foreground">({tr("poids", "weight")} {share.weight})</span></span>
                <span className="tabular-nums">{formatMoney(BigInt(share.amount), currency, locale)}</span>
              </li>
            ))}
          </ul>
        </li>
      ))}
    </ol>
  );
}
