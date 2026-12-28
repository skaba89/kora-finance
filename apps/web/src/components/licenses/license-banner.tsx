"use client";

import { useEffect, useState } from "react";

/** D2-b : bandeau de licence, masquable pour la journée dans cet onglet. Il réapparaît
 * le lendemain (clé datée) ; rien n'est envoyé au serveur. */
export function LicenseBanner({
  companyId,
  message,
  reassurance,
  dismissLabel,
}: {
  companyId: string;
  message: string;
  reassurance: string;
  dismissLabel: string;
}) {
  const key = `kora_license_banner_${companyId}_${new Date().toISOString().slice(0, 10)}`;
  const [hidden, setHidden] = useState(false);
  useEffect(() => {
    // Lecture après hydratation : sessionStorage n'existe pas côté serveur.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    if (window.sessionStorage.getItem(key) === "1") setHidden(true);
  }, [key]);
  if (hidden) return null;
  return (
    <div
      role="note"
      className="mb-4 flex flex-wrap items-start justify-between gap-2 rounded-lg border border-sky-500/60 bg-sky-50 px-4 py-3 text-sm text-sky-950 dark:bg-sky-950/40 dark:text-sky-100"
    >
      <p className="min-w-0">
        {message} {reassurance}
      </p>
      <button
        type="button"
        className="font-medium underline underline-offset-4"
        onClick={() => {
          window.sessionStorage.setItem(key, "1");
          setHidden(true);
        }}
      >
        {dismissLabel}
      </button>
    </div>
  );
}
