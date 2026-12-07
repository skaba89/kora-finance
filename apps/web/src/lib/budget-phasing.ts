/**
 * Saisonnalité des budgets (V07e) : lecture des poids mensuels saisis.
 * Un poids par mois, entier de 0 à 1 000 000, au moins un non nul ; sinon null.
 */
export const MAX_MONTHLY_WEIGHT = 1_000_000;

export function parseMonthlyWeights(values: readonly string[], months: number): number[] | null {
  if (values.length !== months || months === 0) return null;
  const weights: number[] = [];
  for (const raw of values) {
    const text = raw.trim();
    if (!/^\d{1,7}$/.test(text)) return null;
    const weight = Number(text);
    if (weight > MAX_MONTHLY_WEIGHT) return null;
    weights.push(weight);
  }
  return weights.some(weight => weight > 0) ? weights : null;
}
