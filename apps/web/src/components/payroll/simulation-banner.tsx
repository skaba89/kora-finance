import { TriangleAlert } from "lucide-react";

/** Bandeau permanent de toutes les pages de paie (P17, décision D11) : jamais masquable. */
export function SimulationBanner({ english }: { english: boolean }) {
  return (
    <div role="note" data-payroll-simulation className="border-destructive bg-destructive/10 mb-4 flex gap-3 rounded-xl border-2 p-3 text-sm">
      <TriangleAlert aria-hidden className="text-destructive mt-0.5 size-5 shrink-0" />
      <div>
        <p className="font-semibold">{english ? "SIMULATION — not a statutory document" : "SIMULATION — document non réglementaire"}</p>
        <p>
          {english
            ? "Indicative calculation, partly based on a secondary source (CNSS). No payslip or return produced here has legal value, and no accounting entry is created. To be validated by a Guinean chartered accountant."
            : "Calcul indicatif, fondé en partie sur une source secondaire (CNSS). Aucun bulletin ni état produit ici n'a de valeur légale et aucune écriture comptable n'est créée. À valider par un expert-comptable guinéen."}
        </p>
      </div>
    </div>
  );
}
