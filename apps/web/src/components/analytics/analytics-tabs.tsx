import Link from "next/link";

/** Onglets de la page analytique : ventilation par centre (historique) ou par axe. */
export function AnalyticsTabs({ base, yearId, current, english }: { base: string; yearId: string; current: "centres" | "axes"; english: boolean }) {
  const tabs = [
    { id: "centres", label: english ? "By cost centre" : "Par centre", href: `${base}?exercice=${yearId}` },
    { id: "axes", label: english ? "By axis" : "Par axe", href: `${base}?exercice=${yearId}&vue=axes` },
  ];
  return (
    <nav className="mb-4 flex flex-wrap gap-2 text-sm" aria-label={english ? "Cost accounting views" : "Vues analytiques"}>
      {tabs.map(tab => (
        <Link key={tab.id} href={tab.href} aria-current={tab.id === current ? "page" : undefined} className="inline-flex min-h-11 items-center rounded-lg border px-4 aria-[current=page]:bg-primary aria-[current=page]:text-primary-foreground">{tab.label}</Link>
      ))}
    </nav>
  );
}
