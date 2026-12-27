import Link from "next/link";

import { Button } from "@/components/ui/button";
import { interpolate } from "@/lib/i18n/interpolate";
import { tableRange } from "@/lib/table-preferences";

/**
 * Bornes et liens Précédent / Suivant d'une liste paginée par l'API. Rien n'est affiché
 * tant que tout tient sur une page : la liste est alors complète.
 */
export function PageNav({
  label,
  total,
  offset,
  count,
  size,
  previousHref,
  nextHref,
  text,
}: {
  label: string;
  total: number;
  offset: number;
  count: number;
  size: number;
  previousHref: string;
  nextHref: string;
  text: { pageRange: string; previous: string; next: string };
}) {
  if (offset === 0 && count >= total) return null;
  const { from, to } = tableRange(total, offset, count, size);
  return (
    <nav className="mt-3 flex flex-wrap items-center justify-between gap-3 text-sm" aria-label={label}>
      <span className="text-muted-foreground">{interpolate(text.pageRange, { from, to, total })}</span>
      <div className="flex gap-2">
        {offset > 0 ? (
          <Button asChild variant="outline" size="sm">
            <Link href={previousHref}>{text.previous}</Link>
          </Button>
        ) : null}
        {count > 0 && to < total ? (
          <Button asChild variant="outline" size="sm">
            <Link href={nextHref}>{text.next}</Link>
          </Button>
        ) : null}
      </div>
    </nav>
  );
}
