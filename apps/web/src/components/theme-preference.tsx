"use client";

import { ChevronDown, Monitor, Moon, Sun } from "lucide-react";
import { useEffect, useSyncExternalStore } from "react";

type Preference = "system" | "light" | "dark";
const key = "kora-theme";
const eventName = "kora-theme-change";
let fallback: Preference = "system";

function readPreference(): Preference {
  try {
    const value = window.localStorage.getItem(key);
    return value === "light" || value === "dark" || value === "system" ? value : "system";
  } catch {
    return fallback;
  }
}

function subscribe(callback: () => void) {
  window.addEventListener(eventName, callback);
  window.addEventListener("storage", callback);
  return () => {
    window.removeEventListener(eventName, callback);
    window.removeEventListener("storage", callback);
  };
}

const systemPreference = (): Preference => "system";
const systemDark = () => window.matchMedia("(prefers-color-scheme: dark)").matches;
const serverDark = () => false;

function subscribeSystem(callback: () => void) {
  const query = window.matchMedia("(prefers-color-scheme: dark)");
  query.addEventListener("change", callback);
  return () => query.removeEventListener("change", callback);
}

/** Applies only a non-sensitive browser preference, including on cached offline pages. */
export function ThemePreference() {
  const preference = useSyncExternalStore(subscribe, readPreference, systemPreference);
  const dark = useSyncExternalStore(subscribeSystem, systemDark, serverDark);
  useEffect(() => {
    document.documentElement.classList.toggle("dark", preference === "dark" || (preference === "system" && dark));
  }, [preference, dark]);
  return null;
}

const ICONS = { system: Monitor, light: Sun, dark: Moon };

export function ThemeSelector({
  labels,
  variant = "default",
}: {
  labels: { label: string; system: string; light: string; dark: string };
  /** « pill » : sélecteur compact des pages publiques (liste native conservée). */
  variant?: "default" | "pill";
}) {
  const preference = useSyncExternalStore(subscribe, readPreference, systemPreference);
  const select = (
    <select
      aria-label={labels.label}
      value={preference}
      onChange={(event) => {
        const value = event.target.value as Preference;
        fallback = value;
        try { window.localStorage.setItem(key, value); } catch { /* Session-only preference. */ }
        window.dispatchEvent(new Event(eventName));
      }}
      className={
        variant === "pill"
          ? "min-h-11 max-w-full cursor-pointer appearance-none rounded-full border border-slate-300 bg-white pr-9 pl-10 text-sm font-medium text-slate-800 shadow-sm transition-colors hover:border-slate-500 dark:border-slate-600 dark:bg-slate-900 dark:text-slate-100 dark:hover:border-amber-300"
          : "border-input bg-background text-foreground min-h-11 max-w-full rounded-lg border px-2 text-sm"
      }
    >
      <option value="system">{labels.system}</option>
      <option value="light">{labels.light}</option>
      <option value="dark">{labels.dark}</option>
    </select>
  );
  if (variant === "default") return select;

  const Icon = ICONS[preference];
  return (
    <div className="relative inline-flex max-w-full">
      {select}
      <Icon aria-hidden className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-amber-700 dark:text-amber-300" />
      <ChevronDown aria-hidden className="pointer-events-none absolute top-1/2 right-3 size-4 -translate-y-1/2 text-slate-600 dark:text-slate-300" />
    </div>
  );
}
