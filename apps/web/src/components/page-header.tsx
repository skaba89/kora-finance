import type { ReactNode } from "react";

import { FlashBanner } from "@/components/flash/flash-banner";

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: ReactNode }) {
  return (
    <>
      <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div className="min-w-0">
          {/* Lot 13A : accent de marque décoratif, identique sur toutes les pages. */}
          <span aria-hidden className="kfg-title-accent mb-3 block h-0.5 w-10 rounded-full" />
          <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl wrap-break-word">{title}</h1>
          {subtitle ? <p className="text-muted-foreground mt-2 max-w-2xl text-sm leading-relaxed">{subtitle}</p> : null}
        </div>
        {actions}
      </div>
      {/* Confirmation des Server Actions de la page : visible sous le titre (audit UX P2.3). */}
      <FlashBanner />
    </>
  );
}

export function PageSkeleton() {
  return (
    <div className="flex animate-pulse flex-col gap-3" aria-hidden>
      <div className="bg-muted h-7 w-48 rounded" />
      <div className="bg-muted h-4 w-80 max-w-full rounded" />
      <div className="bg-muted mt-4 h-40 rounded" />
    </div>
  );
}
