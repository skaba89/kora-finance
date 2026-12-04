import type { components } from "@/lib/api/schema";

type Module = components["schemas"]["Module"];
type Configuration = components["schemas"]["ModuleConfiguration"];

export type Profile = "pme" | "commerce" | "cabinet" | "complete";

const requested: Record<Exclude<Profile, "complete">, readonly Module[]> = {
  pme: ["accounting", "sales", "purchases", "treasury", "forecast", "offline"],
  commerce: ["sales", "purchases", "treasury", "payments", "makitiplus"],
  cabinet: ["accounting", "firm", "imports", "documents", "tax_reporting", "analytics", "offline"],
};

export function previewProfile(
  profile: Profile,
  catalog: readonly Configuration[],
): { selected: Module[]; unavailable: Module[] } {
  const targets = profile === "complete" ? catalog.filter(row => row.released).map(row => row.module) : requested[profile];
  return previewSelection(targets, catalog);
}

export function previewSelection(
  targets: readonly Module[],
  catalog: readonly Configuration[],
): { selected: Module[]; unavailable: Module[] } {
  const available = new Map(catalog.map(row => [row.module, row]));
  const selected = new Set<Module>();
  const unavailable = new Set<Module>();
  function closure(module: Module, visiting: Set<Module>): Module[] | null {
    const row = available.get(module);
    if (!row?.released || visiting.has(module)) return null;
    const next = new Set(visiting).add(module);
    const result = [module];
    for (const dependency of row.dependencies) {
      const resolved = closure(dependency, next);
      if (resolved === null) return null;
      result.push(...resolved);
    }
    return result;
  }
  for (const moduleId of targets) {
    const resolved = closure(moduleId, new Set());
    if (resolved === null) unavailable.add(moduleId);
    else resolved.forEach(value => selected.add(value));
  }
  return { selected: [...selected].sort(), unavailable: [...unavailable].sort() };
}
