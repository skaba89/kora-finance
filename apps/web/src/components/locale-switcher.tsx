"use client";

import { setLocaleAction } from "@/lib/actions/auth";
import { LOCALES, type Locale } from "@/lib/i18n/config";

const LABELS: Record<Locale, string> = { fr: "Français", en: "English" };

/** Changement de langue : mémorisé dans un cookie, retour sur la page courante. */
export function LocaleSwitcher({
  current,
  label,
  variant = "text",
}: {
  current: Locale;
  label: string;
  /** « segmented » : sélecteur FR/EN des pages publiques. */
  variant?: "text" | "segmented";
}) {
  const other: Locale = current === "fr" ? "en" : "fr";
  return (
    <form
      action={setLocaleAction}
      onSubmit={(event) => {
        const input = event.currentTarget.elements.namedItem("retour");
        if (input instanceof HTMLInputElement) {
          input.value = window.location.pathname + window.location.search;
        }
      }}
    >
      <input type="hidden" name="locale" value={other} />
      <input type="hidden" name="retour" value="/dossiers" />
      {variant === "segmented" ? (
        <div
          role="group"
          aria-label={label}
          className="inline-flex min-h-11 items-stretch rounded-full border border-slate-300 bg-white p-1 shadow-sm dark:border-slate-600 dark:bg-slate-900"
        >
          {LOCALES.map((locale) =>
            locale === current ? (
              <span
                key={locale}
                aria-current="true"
                lang={locale}
                className="inline-flex min-w-11 items-center justify-center rounded-full bg-[#0b2a55] px-3 text-xs font-semibold tracking-wide text-white dark:bg-amber-300 dark:text-[#03142f]"
              >
                <span aria-hidden="true">{locale.toUpperCase()}</span>
                <span className="sr-only">{LABELS[locale]}</span>
              </span>
            ) : (
              <button
                key={locale}
                type="submit"
                className="relative inline-flex min-w-11 cursor-pointer items-center justify-center rounded-full px-3 text-xs font-semibold tracking-wide text-slate-700 transition-colors after:absolute after:inset-x-0 after:-inset-y-1 hover:bg-slate-100 hover:text-slate-950 dark:text-slate-200 dark:hover:bg-slate-800 dark:hover:text-white"
              >
                {/* Nom accessible = texte complet, code visible inclus (WCAG 2.5.3) : pas d'aria-label. */}
                <span className="sr-only">{`${label} : ${LABELS[locale]} `}</span>
                {locale.toUpperCase()}
              </button>
            ),
          )}
        </div>
      ) : (
        <button
          type="submit"
          className="text-muted-foreground hover:text-foreground inline-flex min-h-11 items-center rounded-md px-2 text-sm underline-offset-4 hover:underline"
          aria-label={`${label} : ${LABELS[other]}`}
          lang={other}
        >
          {LABELS[other]}
        </button>
      )}
    </form>
  );
}
