/**
 * Pagination de l'écran Trésorerie : mouvements, relevés et lignes de relevé.
 * L'API plafonne une page à 200 éléments (`MAX_PAGE_SIZE`) ; au-delà, l'écran
 * propose la page suivante au lieu de taire le reste.
 */
export const TREASURY_PAGE_SIZE = 200;

type Query = Record<string, string | string[] | undefined>;

export type TreasuryView = {
  compte?: string;
  releve?: string;
  ligne?: string;
  /** Numéros de page, à partir de 1. */
  mouvements: number;
  releves: number;
  lignes: number;
};

function one(value: string | string[] | undefined): string | undefined {
  return typeof value === "string" ? value : value?.[0];
}

/** Numéro de page sûr : entier ≥ 1 dont le décalage reste un entier exact, sinon 1. */
function page(value: string | string[] | undefined): number {
  const raw = one(value);
  if (raw === undefined || !/^\d+$/.test(raw)) return 1;
  const candidate = Number(raw);
  return candidate >= 1 && Number.isSafeInteger((candidate - 1) * TREASURY_PAGE_SIZE) ? candidate : 1;
}

export function treasuryView(query: Query): TreasuryView {
  return {
    compte: one(query.compte),
    releve: one(query.releve),
    ligne: one(query.ligne),
    mouvements: page(query.mouvements),
    releves: page(query.releves),
    lignes: page(query.lignes),
  };
}

export function pageOffset(pageNumber: number): number {
  return (pageNumber - 1) * TREASURY_PAGE_SIZE;
}

/** Lien relatif vers la même vue modifiée ; la première page et les champs vides sont omis. */
export function treasuryHref(view: TreasuryView, change: Partial<TreasuryView>): string {
  const next = { ...view, ...change };
  const params = new URLSearchParams();
  for (const key of ["compte", "releve", "ligne"] as const) {
    const value = next[key];
    if (value) params.set(key, value);
  }
  for (const key of ["mouvements", "releves", "lignes"] as const) {
    if (next[key] > 1) params.set(key, String(next[key]));
  }
  return `?${params.toString()}`;
}
