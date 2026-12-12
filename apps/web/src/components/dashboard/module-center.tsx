import Link from "next/link";
import { ArrowUpRight, Calculator, ChartColumn, Receipt, ShoppingCart, Wallet, WifiOff } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { components } from "@/lib/api/schema";

type Capability = components["schemas"]["ModuleCapability"];
type ModuleId = Capability["module"];
type Feature = { id: ModuleId; fr: string; en: string; path: string; permission: string };

const moduleIcons = { sales: Receipt, purchases: ShoppingCart, accounting: Calculator, treasury: Wallet, forecast: ChartColumn, offline: WifiOff };

const features: readonly Feature[] = [
  { id: "sales", fr: "Ventes", en: "Sales", path: "ventes", permission: "sales:read" },
  { id: "purchases", fr: "Achats", en: "Purchases", path: "achats", permission: "purchases:read" },
  { id: "accounting", fr: "Comptabilité", en: "Accounting", path: "ecritures", permission: "entries:read" },
  { id: "treasury", fr: "Trésorerie", en: "Treasury", path: "tresorerie", permission: "treasury:read" },
  { id: "forecast", fr: "Prévisions", en: "Forecast", path: "tresorerie/previsions", permission: "treasury:read" },
  { id: "offline", fr: "Hors connexion", en: "Offline", path: "hors-connexion", permission: "entries:write" },
];

export function ModuleCenter({ base, capabilities, allowed, english }: {
  base: string;
  capabilities: readonly Capability[];
  allowed: (permission: string) => boolean;
  english: boolean;
}) {
  const available = features.filter(feature => allowed(feature.permission));
  if (!available.length) return null;
  const enabled = available.filter(feature => capabilities.some(row => row.module === feature.id && row.configured_status === "enabled"));
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">{english ? "Active modules" : "Modules actifs"}</CardTitle>
        <p className="text-muted-foreground text-sm">{enabled.length}/{available.length} {english ? "modules active within your permissions" : "modules actifs dans votre périmètre autorisé"}</p>
      </CardHeader>
      <CardContent className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
        {available.map(feature => {
          const active = enabled.includes(feature);
          const Icon = moduleIcons[feature.id as keyof typeof moduleIcons];
          return (
            <div key={feature.id} className="flex min-h-20 flex-wrap items-center gap-3 rounded-xl border p-3">
              <span className="bg-accent text-accent-foreground flex size-10 shrink-0 items-center justify-center rounded-lg"><Icon aria-hidden className="size-5" /></span>
              <div className="min-w-0 flex-1">
              {active ? (
                <Link
                  aria-label={english ? `Open module: ${feature.en}` : `Ouvrir le module : ${feature.fr}`}
                  className="text-primary inline-flex items-center gap-1 rounded-sm text-sm font-medium hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
                  href={`${base}/${feature.path}`}
                >
                  {english ? feature.en : feature.fr}
                  <ArrowUpRight aria-hidden className="size-3 shrink-0" />
                </Link>
              ) : (
                <span className="text-muted-foreground text-sm">{english ? feature.en : feature.fr}</span>
              )}
              </div>
              <Badge variant={active ? "secondary" : "outline"}>{active ? (english ? "Active" : "Actif") : (english ? "Inactive" : "Inactif")}</Badge>
            </div>
          );
        })}
        <p className="text-muted-foreground text-xs sm:col-span-2 xl:col-span-3">{english ? "Configuration status, not a subscription entitlement. Historical records remain available through the authorized menus." : "État de configuration, sans valeur de droit commercial. Les historiques restent accessibles depuis les menus autorisés."}</p>
      </CardContent>
    </Card>
  );
}
