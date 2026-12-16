import { PageSkeleton } from "@/components/page-header";

// UX-2 : squelette de chargement pour ce segment serveur lourd — les données
// arrivent en streaming, l'écran n'est plus blanc avant le premier rendu.
export default function Loading() {
  return <PageSkeleton />;
}
