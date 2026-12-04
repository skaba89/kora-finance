"use client";

import { useState } from "react";
import type { components } from "@/lib/api/schema";
import { previewProfile, type Profile } from "@/lib/module-profiles";

type Module = components["schemas"]["Module"];
type Row = components["schemas"]["ModuleConfiguration"];

export function ModuleProfilePreview({ catalog, names, english }: { catalog: Row[]; names: Record<Module, [string, string]>; english: boolean }) {
  const [profile, setProfile] = useState<Profile>("pme");
  const { selected, unavailable } = previewProfile(profile, catalog);
  const label = (fr: string, en: string) => english ? en : fr;
  const name = (module: Module) => names[module][english ? 1 : 0];
  return (
    <section className="space-y-3 rounded-xl border bg-card p-4">
      <h3 className="font-semibold">{label("Simulation de profil client", "Client profile preview")}</h3>
      <label className="block space-y-1 text-sm">
        <span>{label("Type de client", "Client type")}</span>
        <select className="bg-background block min-h-11 w-full rounded-lg border px-3" value={profile} onChange={event => setProfile(event.target.value as Profile)}>
          <option value="pme">{label("PME", "SME")}</option>
          <option value="commerce">{label("Commerce", "Retail")}</option>
          <option value="cabinet">{label("Cabinet comptable", "Accounting firm")}</option>
          <option value="complete">{label("Tous les modules livrés", "All released modules")}</option>
        </select>
      </label>
      <p className="text-sm" role="status">{selected.length} {label("modules proposés", "proposed modules")}</p>
      <ul className="flex flex-wrap gap-2">{selected.map(module => <li key={module} className="rounded-full border px-3 py-1 text-sm">{name(module)}</li>)}</ul>
      {unavailable.length > 0 && <p className="text-muted-foreground text-sm">{label("Indisponibles ou prérequis manquants :", "Unavailable or missing prerequisites:")} {unavailable.map(name).join(", ")}</p>}
      <p className="text-muted-foreground text-xs">{label("Simulation uniquement : aucun module ni abonnement n’est modifié.", "Preview only: no module or subscription is changed.")}</p>
    </section>
  );
}
