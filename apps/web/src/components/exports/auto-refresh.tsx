"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

/**
 * Relit la page à intervalle régulier tant qu'une préparation est en cours (L16b).
 * Rendu seulement dans ce cas : aucune requête quand tout est terminé.
 */
export function AutoRefresh({ seconds = 5, message }: { seconds?: number; message: string }) {
  const router = useRouter();
  useEffect(() => {
    const timer = window.setInterval(() => router.refresh(), seconds * 1000);
    return () => window.clearInterval(timer);
  }, [router, seconds]);
  return (
    <p role="status" className="text-muted-foreground mb-4 text-sm">
      {message}
    </p>
  );
}
