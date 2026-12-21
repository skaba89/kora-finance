"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

const INTERVAL_MS = 4000;
const MAX_ATTEMPTS = 30; // ~2 minutes : au-delà, l'utilisateur actualise lui-même.

/** Tant qu'une lecture est en cours, rafraîchit la page (Server Components) à
 * intervalle borné pour afficher le résultat sans action de l'utilisateur. */
export function ReadingAutoRefresh() {
  const router = useRouter();
  useEffect(() => {
    let attempts = 0;
    const timer = window.setInterval(() => {
      attempts += 1;
      if (attempts > MAX_ATTEMPTS) {
        window.clearInterval(timer);
        return;
      }
      router.refresh();
    }, INTERVAL_MS);
    return () => window.clearInterval(timer);
  }, [router]);
  return null;
}
