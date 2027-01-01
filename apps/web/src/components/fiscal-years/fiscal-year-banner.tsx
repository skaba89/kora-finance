import { InlineAction } from "@/components/forms/inline-action";
import type { ActionState } from "@/lib/actions/state";
import type { FiscalYearBannerContent } from "@/lib/fiscal-year-banner";

const TONES = {
  warning:
    "border-amber-500/60 bg-amber-50 text-amber-950 dark:bg-amber-950/40 dark:text-amber-100",
  danger: "border-red-600/60 bg-red-50 text-red-950 dark:bg-red-950/40 dark:text-red-100",
} as const;

/** Alerte de fin d'exercice, sur toutes les pages du dossier : orange quand l'exercice se
 * termine bientôt sans exercice suivant, rouge quand aucun exercice ne couvre aujourd'hui.
 * Bouton de création pour qui a `fiscal_years:manage` (action liée aux dates proposées
 * par le serveur, route de création existante) ; sinon, à qui s'adresser. */
export function FiscalYearBanner({
  content,
  action,
  askManager,
  keepOpen,
  pendingLabel,
}: {
  content: FiscalYearBannerContent;
  /** Absente si la personne ne peut pas créer d'exercice. */
  action: ((state: ActionState) => Promise<ActionState>) | null;
  askManager: string;
  keepOpen: string;
  pendingLabel: string;
}) {
  return (
    <div
      role={content.tone === "danger" ? "alert" : "note"}
      className={`mb-4 flex flex-wrap items-start justify-between gap-3 rounded-lg border px-4 py-3 text-sm ${TONES[content.tone]}`}
    >
      <div className="min-w-0 space-y-1">
        <p className="font-medium">{content.message}</p>
        <p>{action ? keepOpen : askManager}</p>
      </div>
      {action ? (
        <InlineAction action={action} label={content.createLabel} pendingLabel={pendingLabel} variant="secondary" />
      ) : null}
    </div>
  );
}
