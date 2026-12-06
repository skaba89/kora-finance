"use client";

import { useState } from "react";
import { InlineAction } from "@/components/forms/inline-action";
import { applyModuleProfileAction } from "@/lib/actions/modules";
import type { components } from "@/lib/api/schema";
import { prepareProfilePayload, previewProfile, previewSelection, type Profile } from "@/lib/module-profiles";

type Module = components["schemas"]["Module"];
type Row = components["schemas"]["ModuleConfiguration"];

export function ModuleProfilePreview({ clientId, catalog, names, english }: { clientId: string; catalog: Row[]; names: Record<Module, [string, string]>; english: boolean }) {
  const [profile, setProfile] = useState<Profile>("pme");
  const [custom, setCustom] = useState<Module[] | null>(null);
  const preset = previewProfile(profile, catalog);
  const targets = custom ?? preset.selected;
  const { selected, unavailable } = custom === null ? preset : previewSelection(custom, catalog);
  const additions = selected.filter(id => catalog.some(row => row.module === id && row.configured_status !== "enabled"));
  const removals = catalog.filter(row => row.configured_status === "enabled" && !selected.includes(row.module)).map(row => row.module);
  const unchanged = selected.filter(id => catalog.some(row => row.module === id && row.configured_status === "enabled"));
  const label = (fr: string, en: string) => english ? en : fr;
  const name = (module: Module) => names[module][english ? 1 : 0];
  return (
    <section className="space-y-3 rounded-xl border bg-card p-4">
      <h3 className="font-semibold">{label("Simulation de profil client", "Client profile preview")}</h3>
      <label className="block space-y-1 text-sm">
        <span>{label("Type de client", "Client type")}</span>
        <select className="bg-background block min-h-11 w-full rounded-lg border px-3" value={profile} onChange={event => { setProfile(event.target.value as Profile); setCustom(null); }}>
          <option value="pme">{label("PME", "SME")}</option>
          <option value="commerce">{label("Commerce", "Retail")}</option>
          <option value="cabinet">{label("Cabinet comptable", "Accounting firm")}</option>
          <option value="complete">{label("Tous les modules livrés", "All released modules")}</option>
        </select>
      </label>
      <fieldset className="grid gap-2 sm:grid-cols-2">
        <legend className="mb-2 text-sm font-medium">{label("Personnaliser les modules", "Customize modules")}</legend>
        {catalog.map(row => (
          <label key={row.module} className="flex min-h-11 items-center gap-2 rounded-lg border px-3 text-sm">
            <input type="checkbox" checked={targets.includes(row.module)} disabled={!row.released} onChange={event => setCustom(event.target.checked ? [...targets, row.module] : targets.filter(id => id !== row.module))} />
            <span>{name(row.module)}</span>
            {!row.released && <span className="text-muted-foreground text-xs">{label("À venir", "Coming soon")}</span>}
            {row.released && selected.includes(row.module) && !targets.includes(row.module) && <span className="text-muted-foreground text-xs">{label("Prérequis ajouté", "Required dependency added")}</span>}
          </label>
        ))}
      </fieldset>
      <button type="button" className="text-primary min-h-11 rounded-md border px-3 text-sm font-medium hover:bg-accent" onClick={() => setCustom(catalog.filter(row => row.released && row.configured_status === "enabled").map(row => row.module))}>{label("Reprendre la configuration actuelle", "Use current configuration")}</button>
      <p className="text-sm" role="status">{selected.length} {label("modules proposés", "proposed modules")}</p>
      <ul className="flex flex-wrap gap-2">{selected.map(module => <li key={module} className="rounded-full border px-3 py-1 text-sm">{name(module)}</li>)}</ul>
      {unavailable.length > 0 && <p className="text-muted-foreground text-sm">{label("Indisponibles ou prérequis manquants :", "Unavailable or missing prerequisites:")} {unavailable.map(name).join(", ")}</p>}
      <dl className="grid grid-cols-3 gap-2 rounded-lg border p-3 text-center">
        {[[label("À activer", "To enable"), additions.length], [label("À désactiver", "To disable"), removals.length], [label("Maintenus", "Retained"), unchanged.length]].map(([heading, count]) => (
          <div key={heading}>
            <dt className="text-muted-foreground text-xs">{heading}</dt>
            <dd className="text-lg font-semibold tabular-nums">{count}</dd>
          </div>
        ))}
      </dl>
      <div className="grid gap-2 sm:grid-cols-2 text-sm">
        <p>{label("Activations proposées :", "Proposed activations:")} {additions.map(name).join(", ") || "—"}</p>
        <p>{label("Désactivations proposées :", "Proposed deactivations:")} {removals.map(name).join(", ") || "—"}</p>
      </div>
      <p className="text-muted-foreground text-xs">{label("Les modules indisponibles restent exclus. Les historiques et abonnements ne sont pas supprimés.", "Unavailable modules remain excluded. Historical records and subscriptions are not deleted.")}</p>
      {unavailable.length > 0 ? (
        <p className="text-sm">{label("Personnalisez la sélection pour exclure les modules indisponibles avant application.", "Customize the selection to exclude unavailable modules before applying.")}</p>
      ) : (
        <InlineAction
          key={JSON.stringify([selected, catalog.map(row => row.revision)])}
          action={applyModuleProfileAction.bind(null, clientId, prepareProfilePayload(selected, catalog))}
          label={label("Appliquer le profil", "Apply profile")}
          pendingLabel={label("Application…", "Applying…")}
          confirm={label("Appliquer cette configuration à ce client ?", "Apply this configuration to this client?")}
          showSuccess
        />
      )}
    </section>
  );
}
